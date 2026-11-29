from tavily import TavilyClient
import os
from dotenv import load_dotenv

load_dotenv()

client = TavilyClient(
    api_key=os.getenv('TAVILY_API_KEY')
)

def tavily_search(query:str):
    response = client.search(
        query=query,
        max_results=5
    )

    result = []
    for i, r in enumerate(response['results'],1):
        title = r.get("title","Unknown")
        url = r.get('url','')
        content = r.get('content','').strip()
        truncate = lambda x: x if len(x) <=300 else x[:300] +"..."
        score = r.get("score", 0)
        result.append(
            f"{i}. {title}\n"
            f"{truncate(content)}\n"
            f"{url}\n"
            # f"Relevance Score: {score * 100:.2f}%"
        )
    return "\n\n".join(result)
