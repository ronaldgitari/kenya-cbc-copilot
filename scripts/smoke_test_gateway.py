"""Quick manual check that the model gateway is wired up correctly.

Run from the project root (after `pip install -r requirements.txt` and after
copying .env.example to .env with a real OPENAI_API_KEY):

    python scripts/smoke_test_gateway.py

Prints the model's reply, token counts, and latency. No API key is printed --
if something's wrong you'll get a clear error about which env var is missing,
not a leaked secret.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import load_config
from app.gateway.model_gateway import ModelGateway


def main():
    config = load_config()
    gateway = ModelGateway(config.gateway)
    result = gateway.complete(
        system_prompt="You are a terse test assistant.",
        user_prompt="Reply with exactly: gateway ok",
    )
    print(f"Model: {result.model}")
    print(f"Reply: {result.text}")
    print(f"Tokens: in={result.input_tokens} out={result.output_tokens}")
    print(f"Latency: {result.latency_seconds}s")


if __name__ == "__main__":
    main()
