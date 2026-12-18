import pytest

from ytcollector.lang_prefilter.cleaning import (
    DEFAULT_BOILERPLATE_PATTERNS,
    clean_text,
    compile_boilerplate_patterns,
    drop_symbol_only_tokens,
    is_boilerplate_line,
    normalize_whitespace,
    remove_emails,
    remove_emojis,
    remove_hashtags,
    remove_invisible,
    remove_mentions,
    remove_phone_numbers,
    remove_timestamps,
    remove_urls,
)

PATTERNS = compile_boilerplate_patterns(DEFAULT_BOILERPLATE_PATTERNS)


def norm(text: str) -> str:
    return normalize_whitespace(text)


# --------------------------------------------------------------------------- #
# URLs
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Veja https://www.youtube.com/watch?v=abc&t=10 agora", "Veja agora"),
        ("Site http://drfulano.com.br/ aqui", "Site aqui"),
        ("Acesse www.exemplo.com/pagina hoje", "Acesse hoje"),
        ("HTTPS://EXEMPLO.COM/X fim", "fim"),
        ("Link youtu.be/abc123 e bit.ly/xyz", "Link e"),
        ("Loja instagram.com/fulano e site.com.br", "Loja e"),
        ("Árvore linktr.ee/fulano", "Árvore"),
    ],
)
def test_remove_urls(line, expected):
    assert norm(remove_urls(line)) == expected


@pytest.mark.parametrize(
    "line",
    [
        "O Dr. Fulano explicou tudo.",
        "Fim da frase.Com espaço esquecido",
        "Dose de 2.4 mg por semana",
        "Arquivo video.mp4 enviado",
    ],
)
def test_remove_urls_keeps_ordinary_text(line):
    assert norm(remove_urls(line)) == line


# --------------------------------------------------------------------------- #
# E-mails e menções
# --------------------------------------------------------------------------- #


def test_remove_emails():
    assert norm(remove_emails("Escreva para fulano.de.tal+yt@gmail.com hoje")) == "Escreva para hoje"
    assert norm(remove_emails("contato@clinica.com.br")) == ""


def test_remove_mentions():
    assert norm(remove_mentions("Siga @drfulano e @Clinica.Saude no Insta")) == "Siga e no Insta"
    assert norm(remove_mentions("Inscreva-se: @canal_oficial!")) == "Inscreva-se: !"
    assert norm(remove_mentions("Com @dr-fulano hoje")) == "Com hoje"


@pytest.mark.parametrize(
    "line, expected",
    [
        # Menções grudadas umas nas outras.
        ("Veja @renanbotelhodr@drrenanmarciobotelho@cortesrenanbotelhodr", "Veja"),
        # Menção grudada no fim de uma palavra.
        ("Ozempic e Monjaro@fulano funciona", "Ozempic e Monjaro funciona"),
    ],
)
def test_remove_glued_mentions(line, expected):
    assert norm(remove_mentions(line)) == expected


def test_mentions_do_not_eat_emails_when_emails_are_removed_first():
    line = remove_emails("fale com fulano@gmail.com ou @fulano")
    assert norm(remove_mentions(line)) == "fale com ou"


# --------------------------------------------------------------------------- #
# Hashtags
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line, expected",
    [
        # Hashtag isolada no meio da frase: some só o símbolo.
        ("Falei de #ozempic hoje", "Falei de ozempic hoje"),
        ("#Ozempic funciona mesmo?", "Ozempic funciona mesmo?"),
        # Tag colada no fim da linha: some inteira.
        ("Ozempic funciona? #shorts", "Ozempic funciona?"),
        # Linha só de tags.
        ("#mounjaro #ozempic #emagrecimento", ""),
        ("#Shorts", ""),
        # Tags grudadas.
        ("#ozempic#wegovy", ""),
        # Bloco de tags no meio da frase.
        ("Veja #ozempic #wegovy agora", "Veja agora"),
        ("Tags: #a, #b; #c", "Tags:"),
        # Hashtag com acento e underscore.
        ("Resultado #RemédioParaEmagrecer #perda_de_peso", "Resultado"),
        # Hashtags grudadas no fim de uma palavra.
        ("Ozempic e Monjaro#shorts", "Ozempic e Monjaro"),
        ("OZEMPIC OU MOUNJARO#ozempic #emagrecimento #saude", "OZEMPIC OU MOUNJARO"),
        ("Canetas#diabetes#mounjaro#wegovy", "Canetas"),
        # Hashtag grudada no meio da frase: vira palavra separada.
        ("Ozempic#novidade funciona", "Ozempic novidade funciona"),
    ],
)
def test_remove_hashtags(line, expected):
    assert norm(remove_hashtags(line)) == expected


def test_remove_hashtags_ignores_non_hashtags():
    assert norm(remove_hashtags("Programo em C# e F#")) == "Programo em C# e F#"
    assert remove_hashtags("Don&#39;t stop") == "Don&#39;t stop"


def test_clean_text_glued_hashtags_and_mentions_from_real_title():
    title = "Ozempic e Monjaro#shorts @renanbotelhodr@drrenanmarciobotelho@cortesrenanbotelhodr"
    assert clean_text(title, None, PATTERNS) == "Ozempic e Monjaro"


def test_clean_text_keeps_original_case_for_audit():
    assert clean_text("OS MELHORES PROBIÓTICOS NATURAIS!", None, PATTERNS) == "OS MELHORES PROBIÓTICOS NATURAIS!"


# --------------------------------------------------------------------------- #
# Timestamps
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line, expected",
    [
        ("00:00 Introdução", "Introdução"),
        ("1:23:45 Efeitos colaterais", "Efeitos colaterais"),
        ("[12:34] Dose", "[ ] Dose"),
        ("Parte 2 - 05:10", "Parte 2 -"),
    ],
)
def test_remove_timestamps(line, expected):
    assert norm(remove_timestamps(line)) == expected


@pytest.mark.parametrize("line", ["Proporção 1:1", "Começa às 10:30h", "Versão 1.10:3"])
def test_remove_timestamps_keeps_non_timestamps(line):
    assert norm(remove_timestamps(line)) == line


# --------------------------------------------------------------------------- #
# Telefones
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "phone",
    [
        "(11) 99503-8838",
        "(11)99503-8838",
        "(34)991642707",
        "(11)4200-2300",
        "11 99503-8838",
        "99503-8838",
        "+55 11 98765-4321",
        "+55 (11) 98765-4321",
        "+351 912 345 678",
        "+1 (555) 123-4567",
        "0800 123 4567",
        "555-123-4567",
        "5511987654321",
    ],
)
def test_remove_phone_numbers(phone):
    assert norm(remove_phone_numbers(f"Ligue {phone} agora")) == "Ligue agora"


@pytest.mark.parametrize(
    "line",
    [
        "Em 2024 foi aprovado",
        "Entre 2017-2026 os casos subiram",
        "Dose de 2,4 mg por semana",
        "CRM/SP 163.113",
        "Perdi 12 kg em 3 meses",
    ],
)
def test_remove_phone_numbers_keeps_ordinary_numbers(line):
    assert norm(remove_phone_numbers(line)) == line


# --------------------------------------------------------------------------- #
# Emojis e invisíveis
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Ozempic 🔥💉 funciona? 👇", "Ozempic funciona?"),
        ("Brasil 🇧🇷 e Portugal 🇵🇹", "Brasil e Portugal"),
        ("Médico 👨🏽‍⚕️ explica", "Médico explica"),
        ("Passo 1️⃣ e ✅ pronto ❤️", "Passo 1 e pronto"),
        ("Ozempic🔥funciona", "Ozempic funciona"),
        ("▶ Assista ⭐", "Assista"),
    ],
)
def test_remove_emojis(line, expected):
    assert norm(remove_emojis(line)) == expected


def test_remove_emojis_keeps_accented_letters_and_punctuation():
    line = "Ação, coração e pão: é você?"
    assert remove_emojis(line) == line


def test_remove_invisible():
    assert remove_invisible("pala​vra﻿ com\tTAB") == "palavra com TAB"


# --------------------------------------------------------------------------- #
# Boilerplate
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line",
    [
        "Instagram: http://www.instagram.com/fulano",
        "📸 Instagram: @fulano",
        "TikTok: https://www.tiktok.com/@fulano",
        "E-mail: contato@clinica.com",
        "Business inquiries: fulano@gmail.com",
        "👉 Inscreva-se no canal para mais conteúdos!",
        "Subscribe To Beyond The Screen: @beyondthescreen",
        "Ative o sininho para não perder nada",
        "Copyright Disclaimer Under Section 107 of the Copyright Act 1976",
        "All rights reserved.",
        "Todos os direitos reservados",
        "Music: Lofi Beat - Artist",
        "Música por: Fulano",
        "Capítulos:",
        "CHAPTERS",
    ],
)
def test_boilerplate_lines_are_detected(line):
    assert is_boilerplate_line(line, PATTERNS)


@pytest.mark.parametrize(
    "line",
    [
        "Hoje vou mostrar o que vi no Instagram sobre Ozempic",
        "A música não tem nada a ver com o remédio",
        "O site da Anvisa traz a bula completa",
        "Neste vídeo explico os efeitos colaterais da semaglutida",
    ],
)
def test_content_lines_are_not_boilerplate(line):
    assert not is_boilerplate_line(line, PATTERNS)


def test_boilerplate_is_removed_from_description_but_never_from_title():
    title = "Inscreva-se: Ozempic funciona?"
    description = "Explico tudo sobre o remédio.\nInscreva-se no canal!"
    assert clean_text(title, description, PATTERNS) == "Inscreva-se: Ozempic funciona? Explico tudo sobre o remédio."


def test_boilerplate_patterns_are_configurable():
    custom = compile_boilerplate_patterns([r"^patrocinado"])
    description = "Patrocinado por Fulano\nInscreva-se no canal!"
    assert clean_text("", description, custom) == "Inscreva-se no canal!"
    assert clean_text("", description, ()) == "Patrocinado por Fulano Inscreva-se no canal!"


# --------------------------------------------------------------------------- #
# Tokens de símbolo, quebras de linha e espaços
# --------------------------------------------------------------------------- #


def test_drop_symbol_only_tokens():
    assert drop_symbol_only_tokens("Ozempic --- funciona | () ... sim!") == "Ozempic funciona sim!"


def test_normalize_whitespace():
    assert normalize_whitespace("  a \t b\n\nc\r\nd  ") == "a b c d"


def test_clean_text_returns_single_line_without_line_breaks():
    description = "linha um\r\nlinha dois\rlinha três linha quatro\n\n\tlinha   cinco"
    cleaned = clean_text("Título", description, PATTERNS)
    assert cleaned == "Título linha um linha dois linha três linha quatro linha cinco"
    assert "\n" not in cleaned and "\r" not in cleaned and "  " not in cleaned


def test_clean_text_normalizes_stylized_unicode_letters():
    assert clean_text("𝐎𝐳𝐞𝐦𝐩𝐢𝐜 𝘧𝘶𝘯𝘤𝘪𝘰𝘯𝘢", None, PATTERNS) == "Ozempic funciona"


def test_clean_text_concatenates_title_and_description():
    assert clean_text("Título", "Descrição", PATTERNS) == "Título Descrição"
    assert clean_text("Título", None, PATTERNS) == "Título"
    assert clean_text(None, "Descrição", PATTERNS) == "Descrição"


@pytest.mark.parametrize("title, description", [(None, None), ("", ""), ("🔥🔥🔥", "https://x.com\n#a #b\n━━━━━━")])
def test_clean_text_can_end_up_empty(title, description):
    assert clean_text(title, description, PATTERNS) == ""


def test_clean_text_realistic_description():
    description = "\n".join(
        [
            "Consultório: (11)99503-8838 (WhatsApp) / (11)4200-2300",
            "Instagram: http://www.instagram.com/neurocirurgiabr",
            "👉 Inscreva-se no canal para mais conteúdos!",
            "00:00 Introdução",
            "1:23:45 Efeitos colaterais do 𝐎𝐳𝐞𝐦𝐩𝐢𝐜",
            "Copyright Disclaimer Under Section 107 of the Copyright Act 1976",
            "Envie um e-mail para fulano@gmail.com ou fale com @drfulano.",
            "Veja também youtu.be/abc123",
            "━━━━━━━━━━━━━━━━━━",
            "#mounjaro #ozempic #emagrecimento",
        ]
    )
    assert clean_text("Ozempic funciona? 🔥 #shorts", description, PATTERNS) == (
        "Ozempic funciona? Consultório: (WhatsApp) Introdução Efeitos colaterais do Ozempic "
        "Envie um e-mail para ou fale com Veja também"
    )
