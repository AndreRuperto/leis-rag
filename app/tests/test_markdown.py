"""A resposta da IA vem em Markdown: a tela formata sem nunca aceitar HTML nem link estranho."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import main

HTML = (Path(main.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


def run(expression):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node ausente")
    functions = "".join(re.search(rf"    function {name}\(.*?\n    }}\n", HTML, re.S).group(0)
                        for name in ("inlineMarkdown", "markdownBlocks"))
    out = subprocess.run([node, "-e", f"{functions}\nconsole.log(JSON.stringify({expression}));"],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return json.loads(out)


def test_bold_link_and_plain_citation():
    text = '**Sim.** Veja [1] e ([planalto.gov.br](https://planalto.gov.br/l8078.htm)).'
    assert run(f"inlineMarkdown({json.dumps(text)})") == [
        {"tag": "strong", "parts": [{"text": "Sim."}]}, {"text": " Veja [1] e ("},
        {"link": "https://planalto.gov.br/l8078.htm", "text": "planalto.gov.br"}, {"text": ")."}]


def test_unsafe_link_and_html_stay_text():
    for text in ("[clique](javascript:alert(1))", "<img src=x onerror=alert(1)>", "[x](data:text/html,oi)"):
        assert run(f"inlineMarkdown({json.dumps(text)})") == [{"text": text}]
    # O navegador só recebe texto: nada da resposta vira HTML.
    assert "innerHTML" not in HTML and "insertAdjacentHTML" not in HTML


def test_loose_asterisks_and_law_numbers_are_untouched():
    text = "2 * 3 * 4, Lei nº 8.078/1990, art. 49"
    assert run(f"inlineMarkdown({json.dumps(text)})") == [{"text": text}]


def test_blocks():
    text = "## Prazo\nPrimeira\nsegunda\n\n- um\n- dois\n  continua\n\n3. três\n\n4. quatro\n\nFim"
    assert run(f"markdownBlocks({json.dumps(text)})") == [
        {"type": "h4", "text": "Prazo"}, {"type": "p", "text": "Primeira\nsegunda"},
        {"type": "ul", "start": 1, "items": ["um", "dois\ncontinua"]},
        {"type": "ol", "start": 3, "items": ["três", "quatro"]}, {"type": "p", "text": "Fim"}]


def test_answer_uses_the_formatter():
    assert "answer.appendChild(answerBody(" in HTML
