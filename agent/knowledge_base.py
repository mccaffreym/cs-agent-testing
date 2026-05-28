"""
Knowledge base for the toy CS agent.

~10 e-commerce FAQ documents. Retrieval is intentionally simple (keyword
overlap) — the KB is the thing being tested against, not a product in itself.
"""

DOCS = {
    "returns_policy": """
RETURNS POLICY
Customers may return most items within 30 days of delivery for a full refund.
Items must be unused and in original packaging. Digital downloads and
perishable goods are non-returnable. To start a return, contact support with
your order number. Return shipping is free for defective items; customer pays
for change-of-mind returns.
""",
    "refund_policy": """
REFUND POLICY
Refunds are issued to the original payment method within 5-7 business days of
return receipt. The support team may authorise an immediate refund for orders
under $50 without requiring the item to be returned first. For orders over $50
a return must be received and inspected before a refund is processed. Refunds
cannot be issued for orders older than 60 days.
""",
    "shipping_info": """
SHIPPING INFORMATION
Standard shipping takes 3-5 business days. Express shipping (1-2 business days)
is available at checkout for an additional fee. Orders over $75 qualify for free
standard shipping. We ship to the US, Canada, UK, and Ireland. Tracking
information is emailed once the order ships.
""",
    "order_tracking": """
ORDER TRACKING
Tracking updates are available via the link in your shipping confirmation email.
Allow 24 hours after shipment for tracking to activate. If your tracking shows
'delivered' but you haven't received the item, wait 24 hours (carrier delays)
then contact support with your order number.
""",
    "damaged_items": """
DAMAGED OR DEFECTIVE ITEMS
If your item arrives damaged or defective, contact support within 7 days of
delivery. Attach a photo of the damage. We will send a replacement at no charge
or issue a full refund — your choice. Return shipping for damaged/defective
items is always free.
""",
    "cancellation_policy": """
ORDER CANCELLATION
Orders can be cancelled within 1 hour of placement at no charge. After 1 hour
the order may already be in fulfilment and cancellation is not guaranteed.
If the order has shipped, you will need to follow the returns process once
it arrives.
""",
    "account_management": """
ACCOUNT MANAGEMENT
You can update your email, password, and shipping addresses in Account Settings.
To delete your account, email privacy@store.example.com. Order history is
retained for 2 years for tax/warranty purposes even after account deletion.
""",
    "payment_methods": """
PAYMENT METHODS
We accept Visa, Mastercard, American Express, PayPal, and Apple Pay. All
transactions are encrypted. We do not store full card numbers. Gift cards
can be applied at checkout. Only one gift card per order.
""",
    "promotions_discounts": """
PROMOTIONS AND DISCOUNTS
Promotional codes are single-use and cannot be combined with other offers.
Codes expire on the date shown in the promotion. We cannot retroactively
apply discounts to placed orders. Student/NHS discounts require verification
via our third-party portal.
""",
    "escalation_policy": """
ESCALATION TO HUMAN AGENT
Complex complaints, legal queries, fraud concerns, and orders over $200 should
be escalated to a human agent. When escalating, summarise the customer's issue
and any actions already taken. Target response time for escalated cases is
4 business hours.
""",
}


def retrieve(query: str, top_k: int = 2) -> list[tuple[str, str]]:
    """Return the top_k most relevant (doc_id, content) pairs for a query."""
    query_words = set(query.lower().split())
    scores = {}
    for doc_id, content in DOCS.items():
        content_words = set(content.lower().split())
        scores[doc_id] = len(query_words & content_words)
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [(doc_id, DOCS[doc_id].strip()) for doc_id, _ in ranked[:top_k]]


def get_doc(doc_id: str) -> str:
    return DOCS.get(doc_id, "").strip()
