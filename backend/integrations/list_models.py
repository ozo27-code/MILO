"""Prints the Gemini models your API key can use.

Run from the project root:
    python -m backend.integrations.list_models
Then put the model you want in .env:   GEMINI_MODEL=<name>
"""

from ..core import config


def main() -> None:
    if not config.GEMINI_API_KEY:
        print("No GEMINI_API_KEY found. Add it to your .env file first.")
        return
    try:
        from google import genai
    except ImportError:
        print("Run first: pip install google-genai")
        return

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    try:
        names = sorted(
            model.name.replace("models/", "")
            for model in client.models.list()
            if model.name and "gemini" in model.name
        )
    except Exception as error:
        print(f"Could not list models: {str(error)[:200]}")
        return

    print("Models available for your key (pick a 'flash' one for fast replies):")
    for name in names:
        print("  " + name)
    print(f"\nCurrently selected: {config.GEMINI_MODEL}")


if __name__ == "__main__":
    main()
