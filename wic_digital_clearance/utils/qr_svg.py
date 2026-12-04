"""QR code and WIC brand SVG helpers."""
import qrcode
from qrcode.image.svg import SvgPathImage
from urllib.parse import quote

ESPRESSO="#452B1F"
DEEP_BROWN="#3B1E12"
WIC_GOLD="#EBBF63"

def wic_logo_svg(width=220):
    return (
      f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" viewBox="0 0 300 300" role="img" aria-label="WIC">'
      f'<circle cx="150" cy="112" r="96" fill="{ESPRESSO}"/>'
      f'<path d="M75 78 L104 157 L132 78 L159 157 L190 78" fill="none" stroke="{WIC_GOLD}" stroke-width="13"/>'
      f'<circle cx="203" cy="73" r="17" fill="none" stroke="{WIC_GOLD}" stroke-width="10"/>'
      f'<path d="M203 90 L185 157 L230 157" fill="none" stroke="{WIC_GOLD}" stroke-width="10"/>'
      f'<text x="150" y="250" text-anchor="middle" font-family="Georgia,serif" font-size="43" font-weight="bold" fill="{ESPRESSO}">Winzelle</text>'
      f'<text x="150" y="273" text-anchor="middle" font-family="Arial,sans-serif" font-size="12" letter-spacing="1" fill="{ESPRESSO}">INTERNATIONAL COLLEGE</text></svg>'
    )

def qr_svg(data,box_size=6,border=2):
    if not data or len(data)>2048:
        raise ValueError("QR content must be between 1 and 2048 characters.")
    qr=qrcode.QRCode(version=None,error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=box_size,border=border)
    qr.add_data(data)
    qr.make(fit=True)
    svg=qr.make_image(image_factory=SvgPathImage).to_string(encoding="unicode")
    return svg.replace("<svg ",'<svg role="img" aria-label="QR code" ',1)

def verification_qr_svg(base_url,code):
    return qr_svg(f"{base_url.rstrip('/')}/verify/{quote(str(code),safe='')}")
