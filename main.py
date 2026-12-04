import os
from datetime import datetime, timezone
from enum import Enum
import json
from pathlib import Path
import re
from typing import Annotated, Any, Dict, Optional
import uuid

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
import typer

from core.components import InfraPilotError, ResourceNotFoundError, ValidationError, APPROVED_CATEGORIES, SandboxAction, resource_stack
# from engines.catalog import (
#     discover_catalog,
#     find_resource,
#     prompt_variables_from_hcl,
# )
# from engines.sandbox import CONFIGS_ROOT, PROJECT_ROOT, SandboxEngine

CLOUD = os.getenv("CLOUD")

CLI_LOG_FILE = PROJECT_ROOT / ".infrapilot" / "logs" / "cli_runs.jsonl"

app = typer.Typer(
    name="infrapilot",
    help="InfraPilot — Deterministic AWS IaC Golden Path CLI",
    add_completion=False,
)
console = Console()
sandbox = SandboxEngine()

def _log_cli_run(
    *,
    command: str,
    status: str,
    resource: Optional[str] = None,
    category: Optional[str] = None,
    instance_name: Optional[str] = None,
    tfvars_path: Optional[Path] = None,
    details: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> None:
    """Appends a structured audit record for every CLI run to .infrapilot/logs/cli_runs.jsonl."""
    CLI_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "command": command,
        "cloud": CLOUD,
        "category": category,
        "resource": resource,
        "instance_name": instance_name,
        "tfvars_path": str(tfvars_path) if tfvars_path else None,
        "status": status,
        "details": details or {},
        "error": error,
    }
    with CLI_LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def _render_overview() -> None:
    """Welcome screen when running `python main.py` with no arguments."""
    catalog = discover_catalog(CLOUD)
    module_count = sum(len(mods) for mods in catalog.values())

    console.print(
        Panel.fit(
            f"[bold cyan]InfraPilot[/bold cyan] — [white]Deterministic AWS Golden Path CLI[/white]\n"
            f"[dim]Approved Modules Loaded: {module_count} | Cloud Scope: AWS (LocalStack) | Logs: .infrapilot/logs/[/dim]",
            border_style="cyan",
        )
    )

    table = Table(title="Commands", border_style="bright_black", show_lines=True)
    table.add_column("Command (Alias)", style="bold green", no_wrap=True)
    table.add_column("Purpose", style="white")
    table.add_column("Example", style="cyan")

    table.add_row(
        "create (cr)",
        "Prompt variables.tf fields, write .tfvars.json, and validate/plan/apply",
        "python main.py create s3 --plan",
    )
    table.add_row(
        "sandbox",
        "Run validate, plan, apply, or destroy on an existing config instance",
        "python main.py sandbox s3 s3_dev_a1b2c3 --action apply",
    )
    table.add_row(
        "list (ls)",
        "Show approved AWS categories/modules and active .tfvars.json configs",
        "python main.py list",
    )
    console.print(table)


@app.callback(invoke_without_command=True)
def main_callback(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        _render_overview()


# --- 1. CREATE (100% Deterministic Golden Path for Known AWS Resources) ---

@app.command("create")
@app.command("cr", hidden=True)
def create_cmd(
    resource: Annotated[str, typer.Argument(help="Approved AWS resource name (e.g., s3, ec2, rds)")],
    validate: Annotated[
        bool,
        typer.Option("--validate/--no-validate", help="Run tflocal validate after generating .tfvars.json"),
    ] = False,
    audit: Annotated[bool, typer.Option("--audit", help="Audit .tf files, Check for any vulnerability"),] = False
) -> None:
    """Provision an approved AWS resource via static module + dynamic .tfvars.json."""
    clean_resource = resource.strip().lower()
    if clean_resource in resource_stack:
    payload = """|"Operation": CREATE|"Resource": {clean_resource}| """

    try:
        # Step 1: Deterministic catalog lookup (Zero LLM calls)
        try:
            detected_cat, module_dir = find_resource(clean_resource, cloud=CLOUD)
        except ResourceNotFoundError:
            # Resource is not in modules/aws/ yet -> Enforce strict category allowlist before scaffolding
            if category and category.strip().lower() in APPROVED_CATEGORIES:
                clean_cat = category.strip().lower()
                _log_cli_run(
                    command="create",
                    status="SCAFFOLD_REQUIRED",
                    category=clean_cat,
                    resource=clean_resource,
                    details={"reason": "Module missing in approved category"},
                )
                console.print(
                    Panel.fit(
                        f"[bold yellow]Module Not Found in Golden Path:[/bold yellow] aws/{clean_cat}/{clean_resource}\n"
                        f"[white]Category '[cyan]{clean_cat}[/cyan]' is approved — ready to invoke Scaffold Agent.[/white]\n"
                        f"[dim]Hook: agents/scaffolder.py will generate & validate main.tf, variables.tf, outputs.tf here.[/dim]",
                        title="Scaffold Hook",
                        border_style="yellow",
                    )
                )
                raise typer.Exit(code=0)

            _log_cli_run(
                command="create",
                status="BLOCKED_UNAPPROVED",
                category=category,
                resource=clean_resource,
                error="Resource not found in catalog and no approved --category provided.",
            )
            console.print(
                Panel.fit(
                    f"[bold red]Resource '{clean_resource}' is not in the approved AWS catalog.[/bold red]\n"
                    f"Run [cyan]python main.py list[/cyan] to see ready modules, or pass an approved "
                    f"[yellow]--category[/yellow] from: {', '.join(sorted(APPROVED_CATEGORIES))}",
                    title="Catalog Guardrail",
                    border_style="red",
                )
            )
            raise typer.Exit(code=1)

        # Step 2: Dynamically prompt fields directly from variables.tf
        console.print(
            Panel.fit(
                f"Module: [bold cyan]modules/aws/{detected_cat}/{clean_resource}[/bold cyan]\n"
                "[dim]Press Enter on optional variables to accept Terraform defaults.[/dim]",
                title="Golden Path Input",
                border_style="cyan",
            )
        )
        variables = prompt_variables_from_hcl(module_dir)

        # Step 3: Deterministic instance name + write .tfvars.json
        instance_name = _generate_instance_name(clean_resource, variables)
        tfvars_path = sandbox.write_tfvars(
            cloud=CLOUD,
            category=detected_cat,
            resource=clean_resource,
            instance_name=instance_name,
            variables=variables,
        )

        # Step 4: Deterministic Terraform lifecycle checks
        lifecycle_status = "CONFIG_SAVED"
        outputs: Dict[str, Any] = {}

        if validate:
            with console.status(f"[bold green]Validating {detected_cat}/{clean_resource} ({instance_name})..."):
                sandbox.execute(
                    cloud=CLOUD,
                    category=detected_cat,
                    resource=clean_resource,
                    instance_name=instance_name,
                    action="validate",
                )
            lifecycle_status = "VALIDATED"

        if plan or apply:
            with console.status(f"[bold yellow]Running tflocal plan for {instance_name}..."):
                plan_res = sandbox.execute(
                    cloud=CLOUD,
                    category=detected_cat,
                    resource=clean_resource,
                    instance_name=instance_name,
                    action="plan",
                )
            console.print(Panel(plan_res.stdout[-2500:], title="Terraform Plan", border_style="yellow"))
            lifecycle_status = "PLANNED"

        if apply:
            confirmed = typer.confirm(
                f"Apply workspace '{instance_name}' ({detected_cat}/{clean_resource}) to LocalStack?",
                default=False,
            )
            if not confirmed:
                _log_cli_run(
                    command="create",
                    status="CANCELLED_AT_APPLY",
                    category=detected_cat,
                    resource=clean_resource,
                    instance_name=instance_name,
                    tfvars_path=tfvars_path,
                )
                console.print("[bold yellow]Apply cancelled. Your .tfvars.json config is saved.[/bold yellow]")
                raise typer.Exit(code=0)

            with console.status(f"[bold green]Applying {instance_name} on LocalStack..."):
                apply_res = sandbox.execute(
                    cloud=CLOUD,
                    category=detected_cat,
                    resource=clean_resource,
                    instance_name=instance_name,
                    action="apply",
                    auto_approve=True,
                )
            outputs = apply_res.outputs
            lifecycle_status = "APPLIED"

        # Step 5: Audit log & Rich summary
        _log_cli_run(
            command="create",
            status=lifecycle_status,
            category=detected_cat,
            resource=clean_resource,
            instance_name=instance_name,
            tfvars_path=tfvars_path,
            details={"outputs": outputs},
        )

        summary = Table(title="InfraPilot Execution Summary", border_style="green")
        summary.add_column("Field", style="bold magenta")
        summary.add_column("Value", style="white")
        summary.add_row("Category / Resource", f"{detected_cat}/{clean_resource}")
        summary.add_row("Workspace (Deterministic)", instance_name)
        summary.add_row("Config File", str(tfvars_path))
        summary.add_row("Status", f"[bold green]{lifecycle_status}[/bold green]")
        if outputs:
            summary.add_row("Outputs", json.dumps(outputs, indent=2))
        console.print(summary)

    except InfraPilotError as exc:
        _log_cli_run(
            command="create",
            status="ERROR",
            category=detected_cat,
            resource=clean_resource,
            instance_name=instance_name,
            tfvars_path=tfvars_path,
            error=f"{exc.error_code}: {exc.message}",
        )
        console.print(
            Panel.fit(
                f"[bold red]{exc.error_code}:[/bold red] {exc.message}",
                title="Execution Failed",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)


# --- 2. SANDBOX (Direct Lifecycle Control on Existing Instance) ---

@app.command("sandbox")
def sandbox_cmd(
    resource: Annotated[str, typer.Argument(help="Approved AWS resource name (e.g., s3, ec2)")],
    instance_name: Annotated[str, typer.Argument(help="Deterministic workspace ID (e.g., s3_dev_a1b2c3)")],
    action: Annotated[SandboxAction, typer.Option("--action", "-a", help="Terraform action")] = SandboxAction.plan,
    auto_approve: Annotated[bool, typer.Option("--auto-approve", "-y", help="Skip confirmation prompt")] = False,
) -> None:
    """Run validate, plan, apply, or destroy on an existing .tfvars.json workspace."""
    clean_resource = resource.strip().lower()
    detected_cat: Optional[str] = None

    try:
        detected_cat, _ = find_resource(clean_resource, cloud=CLOUD)

        if action in (SandboxAction.apply, SandboxAction.destroy) and not auto_approve:
            confirmed = typer.confirm(
                f"Run `tflocal {action.value}` on {detected_cat}/{clean_resource} workspace '{instance_name}'?",
                default=False,
            )
            if not confirmed:
                _log_cli_run(
                    command="sandbox",
                    status="CANCELLED",
                    category=detected_cat,
                    resource=clean_resource,
                    instance_name=instance_name,
                    details={"action": action.value},
                )
                console.print("[bold yellow]Sandbox action cancelled.[/bold yellow]")
                raise typer.Exit(code=0)

        with console.status(f"[bold green]Running `tflocal {action.value}` on {instance_name}..."):
            res = sandbox.execute(
                cloud=CLOUD,
                category=detected_cat,
                resource=clean_resource,
                instance_name=instance_name,
                action=action.value,
                auto_approve=(action in (SandboxAction.apply, SandboxAction.destroy)),
            )

        _log_cli_run(
            command="sandbox",
            status=res.status,
            category=detected_cat,
            resource=clean_resource,
            instance_name=res.workspace,
            tfvars_path=res.tfvars_path,
            details={"action": res.action, "duration_sec": res.duration_sec, "outputs": res.outputs},
        )

        console.print(
            Panel(
                res.stdout[-2500:] if res.stdout else f"Completed in {res.duration_sec}s",
                title=f"Sandbox {res.action.upper()} — {res.workspace} ({res.duration_sec}s)",
                border_style="green",
            )
        )
        if res.outputs:
            console.print(Panel.fit(json.dumps(res.outputs, indent=2), title="Terraform Outputs", border_style="cyan"))

    except InfraPilotError as exc:
        _log_cli_run(
            command="sandbox",
            status="ERROR",
            category=detected_cat,
            resource=clean_resource,
            instance_name=instance_name,
            details={"action": action.value},
            error=f"{exc.error_code}: {exc.message}",
        )
        console.print(
            Panel.fit(
                f"[bold red]{exc.error_code}:[/bold red] {exc.message}",
                title="Sandbox Error",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)


# --- 3. LIST (Inspect Auto-Discovered Modules & Active Configs) ---

@app.command("list")
@app.command("ls", hidden=True)
def list_cmd() -> None:
    """List all approved AWS modules and generated .tfvars.json instances."""
    catalog = discover_catalog(CLOUD)

    table = Table(title="Approved AWS Catalog & Saved Instances", border_style="cyan", show_lines=True)
    table.add_column("Category", style="bold yellow")
    table.add_column("Resource", style="bold green")
    table.add_column("Saved Workspaces (.tfvars.json)", style="white")

    if not catalog:
        console.print("[yellow]No modules found under modules/aws/<category>/<resource>/.[/yellow]")
        return

    for cat, resources in catalog.items():
        for res_name in resources:
            cfg_dir = CONFIGS_ROOT / CLOUD / cat / res_name
            instances = sorted(p.name.removesuffix(".tfvars.json") for p in cfg_dir.glob("*.tfvars.json")) if cfg_dir.exists() else []
            table.add_row(cat, res_name, ", ".join(instances) if instances else "[dim]none[/dim]")

    console.print(table)
    _log_cli_run(command="list", status="SUCCESS", details={"categories": list(catalog.keys())})


if __name__ == "__main__":
    app()