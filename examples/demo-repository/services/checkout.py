from services.payment import PaymentService


class CheckoutService:

    def complete_order(self, amount):
        payment = PaymentService()
        return payment.process_payment(amount)
