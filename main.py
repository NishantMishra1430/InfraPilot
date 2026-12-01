import typer
import uuid
from typing import Annotated, Any, Dict, Optional
from rich.console import Console
from rich.panel import Panel
from datetime import datetime, timezone

app = typer.Typer(help="InfraPilot")
console = Console()

def crete_session_context(user: str)-> Dict[str, Any]:
    """Builds the in-memory session dictionaryfor the Active Session"""
    return{
        "session_id": uuid.uuid4().hex[:8],
        "username": user,
        "role": "pending_auth",
        "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%d  %H:%M:%S UTC"),
    }

def start_interactive_session(session: Dict[str, Any]) -> None:
    """Starts the interactive query loop between the user and InfraPilot."""
    username = session["username"]
    session_id = session["session_id"]

    console.print(
        Panel.fit(
            f"[bold green]Session Established![/bold green]\n"
            f"User: [cyan]{username}[/cyan]  |  Session ID: [yellow]{session_id}[/yellow]\n"
            f"[dim]Type your infrastructure query below. Type 'exit' or 'quit' to close.[/dim]",
            title="InfraPilot Session",
            border_style="green",
        )
    )

    while True:
        try:
            query = console.input(f"\n[bold cyan]{username}@infrapilot>[/bold cyan] ").strip()
        except (KeyboardInterrupt, EOFError): # any keyboard intruption breaks session
            console.print("\n[bold yellow]Session terminated by user.[/bold yellow]")
            break

        if not query:
            continue

        if query.lower() in ("exit", "quit"):
            console.print(
                f"[bold yellow]Closing session {session_id}. Goodbye, {username}![/bold yellow]"
            )
            break

        if query.lower() == "clear":
            console.clear()
            continue

        console.print(
            Panel(
                f"[bold white]Query received:[/bold white] [cyan]{query}[/cyan]\n"
                f"[dim]Handler not connected yet — ready to route to InfraPilot engine.[/dim]",
                border_style="blue",
            )
        )

@app.command()
def main(
    username: Annotated[Optional[str], typer.Option("--username", "-u", help="User name for session Login")] = None,
) -> None:
    """Entry Point for InfraPilot CLI..."""
    
    if not username or not username.strip():
        username = typer.prompt("Username: ")
    user = username.strip().lower()
    
    if not user:
        console.print("[bold red]Error:[/bold red] Username cannot be empty.")
        raise typer.Exit(code=1)

    password = typer.prompt("Password: ", hide_input=True)
    if not password:
        console.print("[bold red]Error:[/bold red] Password cannot be empty.")
        raise typer.Exit(code=1)
    
    # All DB Search and Agent Calling called here

    session = crete_session_context(user)
if __name__ == "__main__":
    app()