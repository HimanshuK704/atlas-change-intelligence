from services.checkout import CheckoutService


def test_checkout():
    checkout = CheckoutService()
    assert checkout.complete_order(100) == 100
