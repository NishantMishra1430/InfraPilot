import typer
from rich.console import Console
from core.components import resource_stack
from pathlib import Path
from agent.agent import llm, agent
from core.exception import InfraPilotError, ResourceCategoryUnavailable
from core.provider import terraform_provider
from core.function import askResourceCategory, SaveResponse, update_resource_stack, ask_and_validate_resource, clean_hcl

console = Console()
app = typer.Typer()
generate = typer.Typer()
app.add_typer(generate, name="generate")

@generate.command("resource")
def generate_resource() -> None:
    try:
        console.print("Currently Available Service Category...")
        console.print(f"\n[bold green]{resource_stack}[/]")

        resourceCategory = askResourceCategory()
        resource = ask_and_validate_resource(resourceCategory)
        resource_path = Path("Terraform") / resourceCategory / resource

        response = agent.invoke({
            "category": resourceCategory,
            "resource": resource,
            "requirements": "Standard Default",
        })

        clean_response = clean_hcl(response.content)
        if not clean_response:
            raise InfraPilotError("LLM returned empty Terraform code.")      

        resource_path.mkdir(parents=True, exist_ok=True)
        SaveResponse(clean_response, path=resource_path / "main.tf")
        SaveResponse(terraform_provider, path=resource_path / "provider.tf")
        update_resource_stack(resourceCategory, resource)
        
        console.print(f"[bold green]Ready:[/] {resource_path}")

    except InfraPilotError as err:
        console.print(f"[bold red]Error:[/] {err}")
        raise typer.Exit(code=1)
  

if __name__ == "__main__":
  app()