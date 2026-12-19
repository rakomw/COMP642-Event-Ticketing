from fastapi import APIRouter, HTTPException, Response

from app.core.config import DEMO_MODE
from app.core.dependencies import CurrentUser, Database
from app.models.api import Purchase, RecordId
from app.services.checkout import PurchaseError, buy_tickets, order_history, order_receipt
from app.services.tickets import TicketEmailError, send_ticket_email, ticket_filename, ticket_pdf

router = APIRouter(tags=["orders"])


@router.post("/orders", status_code=201)
def create_order(body: Purchase, user: CurrentUser, session: Database):
    if not DEMO_MODE and body.simulate_payment_result != "approved":
        raise HTTPException(400, "Decline simulation is available in demo mode")
    try:
        return buy_tickets(session, user.id, body)
    except PurchaseError as error:
        raise HTTPException(error.status_code, str(error)) from error


@router.get("/users/me/orders")
def my_orders(user: CurrentUser, session: Database):
    return order_history(session, user.id)


@router.get("/users/{user_id}/orders")
def user_orders(user_id: RecordId, user: CurrentUser, session: Database):
    if user.id != user_id and user.role != "admin":
        raise HTTPException(403, "You can only read your own orders")
    return order_history(session, user_id)


def require_receipt(session, user_id, order_id):
    receipt = order_receipt(session, user_id, order_id)
    if receipt is None:
        raise HTTPException(404, "Paid order not found")
    return receipt


@router.get("/orders/{order_id}")
def receipt(order_id: RecordId, user: CurrentUser, session: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return require_receipt(session, user.id, order_id)


@router.get("/orders/{order_id}/ticket.pdf", response_class=Response)
def download_ticket(order_id: RecordId, user: CurrentUser, session: Database):
    receipt = require_receipt(session, user.id, order_id)
    return Response(
        ticket_pdf(receipt), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ticket_filename(order_id)}"',
                 "Cache-Control": "no-store"},
    )


@router.post("/orders/{order_id}/email")
def email_ticket(order_id: RecordId, user: CurrentUser, session: Database):
    receipt = require_receipt(session, user.id, order_id)
    session.close()  # Release the SQL connection before waiting for SMTP.
    try:
        send_ticket_email(user.email, receipt)
    except TicketEmailError as error:
        raise HTTPException(503, str(error)) from error
    return {"email": user.email}
