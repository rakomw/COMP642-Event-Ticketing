import smtplib
import ssl
from email.headerregistry import Address
from email.message import EmailMessage
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from app.core import config


class TicketEmailError(Exception):
    pass


def ticket_filename(order_id):
    return f"event-tickets-{order_id}.pdf"


def dollars(cents):
    return f"${cents // 100:,}.{cents % 100:02d}"


def ticket_pdf(receipt):
    output = BytesIO()
    order_id = receipt["id"]
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#174ac1")
    story = [
        Paragraph("Event tickets", styles["Title"]),
        Paragraph(f"Confirmed order #{order_id} · {dollars(receipt['total_cents'])}", styles["Heading2"]),
    ]
    for item in receipt["items"]:
        starts_at = item["starts_at"].strftime("%B %d, %Y at %H:%M %Z")
        line = f"{item['quantity']} × {item['ticket_type']} · {dollars(item['unit_price_cents'])} each"
        story.append(KeepTogether([
            Paragraph(escape(item["event_title"]), styles["Heading3"]),
            Paragraph(escape(starts_at), styles["BodyText"]),
            Paragraph(escape(f"{item['venue']} · {item['venue_address']}"), styles["BodyText"]),
            Paragraph(escape(line), styles["BodyText"]),
            Spacer(1, 12),
        ]))
    if receipt["payment_reference"]:
        story.append(Paragraph(
            f"Simulated payment reference {escape(receipt['payment_reference'])}", styles["BodyText"]
        ))
    SimpleDocTemplate(output, pagesize=letter, title=f"Event tickets · Order {order_id}").build(story)
    return output.getvalue()


def send_ticket_email(recipient, receipt):
    if not config.SMTP_HOST:
        raise TicketEmailError("Ticket email is temporarily unavailable")

    try:
        message = EmailMessage()
        message["From"] = Address(addr_spec=config.SMTP_FROM)
        message["To"] = Address(addr_spec=recipient)
        message["Subject"] = f"Event tickets for order #{receipt['id']}"
        message.set_content(f"Your tickets for order #{receipt['id']} are attached as a PDF.")
        message.add_attachment(ticket_pdf(receipt), maintype="application", subtype="pdf",
                               filename=ticket_filename(receipt["id"]))

        options = {"host": config.SMTP_HOST, "port": config.SMTP_PORT, "timeout": 5}
        if config.SMTP_SECURITY == "tls":
            connection = smtplib.SMTP_SSL(**options, context=ssl.create_default_context())
        else:
            connection = smtplib.SMTP(**options)
        try:
            if config.SMTP_SECURITY == "starttls":
                connection.starttls(context=ssl.create_default_context())
            if config.SMTP_USERNAME:
                connection.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            connection.send_message(message, to_addrs=[message["To"].addresses[0].addr_spec])
        finally:
            connection.close()
    except (OSError, smtplib.SMTPException, ValueError) as error:
        raise TicketEmailError("Ticket email could not be sent. You can still download the PDF.") from error
