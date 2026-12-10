import json
from pathlib import Path
import hcl2
import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt

from core.components import resource_stack
from agent import askResourceCategory, InfraPilotError

console = Console()
app = typer.Typer()
create = typer.Typer()
app.add_typer(create, name="create")

def _strip_quotes(val):
    if isinstance(val, str) and len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    return val

def get_variables_from_main_tf(main_tf: Path) -> list[dict]:
    if not main_tf.exists() or not main_tf.read_text(encoding="utf-8").strip():
        raise InfraPilotError(f"Missing or empty Terraform blueprint: {main_tf}")

    try:
        with main_tf.open("r", encoding="utf-8") as f:
            parsed = hcl2.load(f)
    except Exception as exc:
        raise InfraPilotError(f"Invalid HCL syntax in {main_tf}: {exc}")

    variables = []
    for var_block in parsed.get("variable", []):
        for name, cfg in var_block.items():
            clean_name = _strip_quotes(name).strip()
            raw_type = _strip_quotes(str(cfg.get("type", "string"))).strip("${} ").lower()
            has_default = "default" in cfg

            variables.append({
                "name": clean_name,
                "type": raw_type,
                "description": _strip_quotes(cfg.get("description", f"Enter value for {clean_name}")),
                "required": not has_default,
                "default": _strip_quotes(cfg.get("default")),
            })
    return variables


def parse_and_validate_value(raw_value: str, expected_type: str):
    """Converts string CLI input into the exact Python type expected by Terraform."""
    if expected_type == "number":
        try:
            return int(raw_value)
        except ValueError:
            try:
                return float(raw_value)
            except ValueError:
                raise ValueError("Expected a valid number (e.g., 20).")

    if expected_type == "bool":
        lowered = raw_value.lower()
        if lowered in ("true", "yes", "y"):
            return True
        if lowered in ("false", "no", "n"):
            return False
        raise ValueError("Expected a boolean: true or false.")

    return raw_value


def prompt_variable_values(variables: list[dict]) -> dict:
    """Shows variable metadata and collects validated inputs from the developer."""
    collected = {}

    for var in variables:
        name = var["name"]
        vtype = var["type"]
        desc = var["description"]
        required = var["required"]
        default_val = var["default"]

        # Skip complex types (map/list) gracefully using their default
        if vtype.startswith(("map", "list", "set", "object")):
            collected[name] = default_val if not required else {}
            console.print(f"\n[dim]Skipping complex variable '{name}' ({vtype}) -> using {collected[name]}[/]")
            continue

        default_display = "[bold red]None (Required)[/]" if required else f"[cyan]{default_val}[/]"
        console.print(
            f"\n[bold yellow]name[/]          : {name}\n"
            f"[bold yellow]default[/]       : {default_display}\n"
            f"[bold yellow]description[/]   : {desc}\n"
            f"[bold yellow]inputDataType[/] : {vtype}"
        )

        while True:
            raw_input = Prompt.ask(f"Enter the [green]{name}[/]", default="" if not required else None).strip()

            # Optional field + blank Enter -> keep blueprint default
            if not raw_input:
                if required:
                    console.print("[bold red]Invalid:[/] This field is required. Please enter a value.")
                    continue
                collected[name] = default_val
                break

            try:
                collected[name] = parse_and_validate_value(raw_input, vtype)
                break
            except ValueError as err:
                console.print(f"[bold red]Invalid {vtype}:[/] {err}")

    return collected


def validate_safe_name(name: str, label: str) -> str:
    cleaned = name.strip().lower()
    if not cleaned or not cleaned.replace("-", "").replace("_", "").isalnum():
        raise InfraPilotError(f"Invalid {label}. Use only letters, numbers, '-' or '_'.")
    return cleaned


def build_tfvars_content(
    config: dict,
    category: str,
    resource: str,
    workspace: str,
    tfvars_path: Path,
) -> str:
    """Formats HCL .tfvars content with Human-in-the-Loop review commands at the top."""
    module_dir = f"Terraform/{category}/{resource}"
    abs_tfvars = tfvars_path.resolve()

    header_lines = [
        "# ============================================================",
        "# InfraPilot Deployment Config (Verify values before applying)",
        f"# Resource  : {category}/{resource}",
        f"# Workspace : {workspace}",
        "#",
        "# Run Commands:",
        f"#   tflocal -chdir={module_dir} init",
        f"#   tflocal -chdir={module_dir} workspace select -or-create {workspace}",
        f'#   tflocal -chdir={module_dir} plan -var-file="{abs_tfvars}"',
        f'#   tflocal -chdir={module_dir} apply -var-file="{abs_tfvars}"',
        "# ============================================================",
        "",
    ]

    # json.dumps formats string -> "val", int -> 20, bool -> true/false (valid HCL)
    body_lines = [f'{key.strip().strip(chr(34))} = {json.dumps(value)}' for key, value in config.items()]
    return "\n".join(header_lines + body_lines) + "\n"


@create.command("resource")
def create_resource() -> None:
    try:
        console.print("\nWelcome To [bold green]InfraPilot[/]...")
        console.print("\nAvailable [bold magenta]Resources[/]...")
        console.print(f"\n[yellow]{resource_stack}[/]")

        resource_category = askResourceCategory()
        resource = Prompt.ask("Enter the [green]Resource[/] Name").lower().strip()

        if not resource or resource not in resource_stack[resource_category]:
            raise InfraPilotError("Warning: Enter a Valid Resource Name...")

        main_tf_path = Path("Terraform") / resource_category / resource / "main.tf"
        variables = get_variables_from_main_tf(main_tf_path)

        # 1. Dynamic variable prompting & validation
        config = prompt_variable_values(variables)

        # 2. Ask .tfvars filename
        console.print("\n[bold cyan]--- Deployment Output Settings ---[/]")
        raw_filename = Prompt.ask("Enter the [green].tfvars[/] file name (e.g., dev-ec2)")
        file_stem = validate_safe_name(raw_filename.removesuffix(".tfvars"), "filename")
        tfvars_filename = f"{file_stem}.tfvars"

        deploy_dir = Path("InfraDeployment") / resource_category / resource
        tfvars_path = deploy_dir / tfvars_filename

        if tfvars_path.exists():
            overwrite = Confirm.ask(
                f"[bold yellow]{tfvars_path}[/] already exists. Overwrite it?",
                default=False,
            )
            if not overwrite:
                raise InfraPilotError("Aborted to protect existing .tfvars configuration.")

        # 3. Show default workspace note & ask target workspace
        console.print("[dim]Terraform default workspace: 'default' (avoid using 'default' for isolated deployments)[/]")
        raw_workspace = Prompt.ask("Enter the [green]Terraform workspace[/]", default=file_stem)
        workspace = validate_safe_name(raw_workspace, "workspace name")

        if workspace == "default":
            console.print("[bold yellow]Warning:[/] Using 'default' workspace can overwrite previous resources.")

        # 4. Build & save .tfvars file
        content = build_tfvars_content(
            config=config,
            category=resource_category,
            resource=resource,
            workspace=workspace,
            tfvars_path=tfvars_path,
        )
        deploy_dir.mkdir(parents=True, exist_ok=True)
        tfvars_path.write_text(content, encoding="utf-8")

        console.print(
            Panel.fit(
                f"[bold green]Saved:[/] {tfvars_path}\n"
                f"[bold cyan]Workspace:[/] {workspace}\n\n"
                "[dim]Open the file to review values, then run the commands listed at the top.[/]",
                title="InfraPilot Config Ready",
                border_style="green",
            )
        )

    except InfraPilotError as err:
        console.print(f"\n[bold red]Error:[/] {err}")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()