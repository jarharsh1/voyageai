from tools.flight_tool import search_flights
from tools.tavily_tool import tavily_search
from backend import run_travel_agent

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

console = Console()

# print(search_flights("Riyadh to Delhi"))
# print(search_flights("Delhi to Deoghar"))

console.print(
    Panel.fit(
        "[bold cyan]VoyageAI[/bold cyan]\n"
        "AI Travel Planning Assistant",
        border_style="cyan"
    )
)

console.print("\n[bold yellow]Enter your journey requirements:[/bold yellow]\n")

user_input = input("")

with console.status("Preparing your travel plan...", spinner="dots"):
    res = run_travel_agent(user_input=user_input)

console.rule("[bold cyan]Agent Response[/bold cyan]")

console.print(Markdown(res["answer"]))

console.rule("[bold cyan]Execution Details[/bold cyan]")

console.print(f"Thread ID: {res['thread_id']}")
console.print(f"LLM Calls: {res['llm_calls']}")

console.rule("[bold cyan] Flight Tool Output[/bold cyan]")
console.print(res.get('flight_results') or "NO flight data")

console.rule("[bold cyan] Flight Tool Output[/bold cyan]")
console.print(res.get('hotel_results') or "NO Hotel data")
