class PaymentService:

    def process_payment(self, amount):
        if amount <= 0:
            raise ValueError("Payment amount must be positive")

        return amount
