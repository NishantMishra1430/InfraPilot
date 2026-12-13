import typer
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from core.function import _strip_quotes, get_variables_from_main_tf, parse_and_validate_value, prompt_variable_values, validate_safe_name, build_tfvars_content, askResourceCategory
from core.components import resource_stack
from core.exception import InfraPilotError, InvalidResource, SystemAbort

console = Console()
app = typer.Typer()
create = typer.Typer()
app.add_typer(create, name="create")

@create.command("resource")
def create_resource() -> None:
    try:
        console.print("\nWelcome To [bold green]InfraPilot[/]...")
        console.print("\nAvailable [bold magenta]Resources[/]...")
        console.print(f"\n[yellow]{resource_stack}[/]")

        resource_category = askResourceCategory()
        resource = Prompt.ask("Enter the [green]Resource[/] Name").lower().strip()

        if not resource or resource not in resource_stack[resource_category]:
            raise InvalidResource("Warning: Enter a Valid Resource Name...")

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
                raise SystemAbort("Aborted to protect existing .tfvars configuration.")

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