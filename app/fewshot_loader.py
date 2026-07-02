from pathlib import Path


FEWSHOT_FOLDER = Path("data/GenAI_SampleConversations")


def load_fewshot_examples() -> str:
    """
    Loads all .md conversation files and merges them
    into a single few-shot prompt block.
    """

    examples = []

    if not FEWSHOT_FOLDER.exists():
        return ""

    files = sorted(FEWSHOT_FOLDER.glob("*.md"))

    for file in files:

        try:

            with open(file, "r", encoding="utf-8") as f:

                content = f.read().strip()

                if content:
                    examples.append(content)

        except Exception as e:

            print(f"Error loading {file}: {e}")

    return "\n\n--------------------\n\n".join(examples)