"""What the tokens command says: its usage and the two messages of check."""

USAGE = """python -m causeurs.cli.tokens: write tokens.css from tokens.json, or check its colours.

css [out]      write the CSS (default: static/css/tokens.css)
check [json]   check every text and control colour pair in both themes against WCAG 2.1;
               print one line per failing pair and exit 1 if any fail
"""
MISSING = "missing {name}"
FAILING_PAIR = "{theme} {fg}/{bg}: {ratio:.2f} < {minimum}"
