from pathlib import Path


def test_system_prompt_matches_take_home_verbatim():
    root = Path(__file__).resolve().parents[1]
    expected = (
        "You are OptiBot, the customer-support bot for OptiSigns.com.\n"
        "• Tone: helpful, factual, concise.\n"
        "• Only answer using the uploaded docs.\n"
        "• Max 5 bullet points; else link to the doc.\n"
        '• Cite up to 3 "Article URL:" lines per reply.\n'
    )
    assert (root / "prompt.txt").read_text(encoding="utf-8") == expected
