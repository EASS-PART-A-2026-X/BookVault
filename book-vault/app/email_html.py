"""The designed version of an email: a dark card like the site, with one big button.

Mail apps support little CSS, so this is a table with inline styles and no pictures.
"""

from html import escape

FONT = "font-family:Avenir,'Segoe UI',Helvetica,Arial,sans-serif"
TEXT = f"margin:0 0 16px;{FONT};font-size:16px;line-height:1.5;color:#ece8df"
NOTE = f"margin:0;{FONT};font-size:13px;line-height:1.5;color:#9b968b"


def button_email(
    *, title: str, paragraphs: list[str], button: str, link: str, footnote: str
) -> str:
    """Every value is plain text and gets escaped: names are typed by users."""
    text = "\n".join(f'<p style="{TEXT}">{escape(p)}</p>' for p in paragraphs)
    return f"""\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>{escape(title)}</title>
</head>
<body style="margin:0;padding:0;background:#050505">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#050505">
<tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#101011"
 style="max-width:480px;border:1px solid #3c3c40;border-radius:6px">
<tr><td style="padding:32px 28px">
<p style="margin:0 0 24px;font-family:Palatino,Georgia,serif;font-size:18px;\
letter-spacing:4px;color:#c9a961">BOOK VAULT</p>
<h1 style="margin:0 0 20px;font-family:Palatino,Georgia,serif;font-size:26px;\
font-weight:normal;color:#ece8df">{escape(title)}</h1>
{text}
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:28px 0">
<tr><td bgcolor="#c9a961" style="border-radius:4px">
<a href="{escape(link)}" target="_blank" style="display:inline-block;padding:14px 32px;{FONT};\
font-size:16px;font-weight:bold;color:#0b0b0c;text-decoration:none">{escape(button)}</a>
</td></tr>
</table>
<p style="{NOTE}">{escape(footnote)}</p>
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>
"""
