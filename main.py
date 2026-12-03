from typing import Annotated
import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from agents.cmd_manager.agent import get_infrapilot_agent
from core.components import InfraPilotError

app = typer.Typer(
    name="infrapilot",
    help="InfraPilot — Stateless AWS IaC, FinOps & DevSecOps CLI",
    no_args_is_help=True,
)
console = Console()


def _invoke_agent(mode: str, user_payload: str) -> str:
    """Single clean bridge between any Typer command and the LangChain agent."""
    agent = get_infrapilot_agent()
    prompt_message = f"[MODE: {mode}] {user_payload}"

    result = agent.invoke(
        {"messages": [{"role": "user", "content": prompt_message}]}
    )
    return result["messages"][-1].content


@app.command("create")
@app.command("cr", hidden=True)
def create_cmd(
    query: Annotated[
        str,
        typer.Argument(help="Infrastructure request (e.g., 'create an encrypted rds postgres')"),
    ],
    validate: Annotated[
        bool,
        typer.Option("--validate/--no-validate", help="Run tflocal validate after creating tfvars"),
    ] = True,
    audit: Annotated[
        bool,
        typer.Option("--audit", help="Run security audit immediately after creation"),
    ] = False,
) -> None:
    """Configure an approved AWS Terraform module with dynamic .tfvars.json."""
    clean_query = query.strip()
    if not clean_query:
        console.print("[bold red]Error:[/bold red] Query cannot be empty.")
        raise typer.Exit(code=1)

    payload = (
        f"Cloud: aws | User request: {clean_query} | "
        f"Run validate: {validate} | Run audit: {audit}"
    )

    try:
        console.print(f"[bold cyan]InfraPilot[/bold cyan] processing: [white]{clean_query}[/white]\n")
        final_output = _invoke_agent("CREATE", payload)

        console.print(
            Panel(
                Markdown(final_output),
                title="InfraPilot Create Result",
                border_style="green",
            )
        )
    except InfraPilotError as exc:
        console.print(
            Panel.fit(
                f"[bold red]{exc.error_code}:[/bold red] {exc.message}",
                title="Execution Blocked",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)
    except Exception as exc:
        console.print(
            Panel.fit(
                f"[bold red]Unexpected Error:[/bold red] {exc}",
                title="CLI Error",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()