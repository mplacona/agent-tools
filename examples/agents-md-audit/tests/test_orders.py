import unittest

from orders.api import create_order


class Orders(unittest.TestCase):
    def test_create(self):
        order = create_order({"id": "o1", "customer_email": "a@example.com", "total_cents": 1250})
        self.assertEqual(order["currency"], "GBP")

    def test_negative_total(self):
        with self.assertRaises(ValueError):
            create_order({"id": "o1", "customer_email": "a@example.com", "total_cents": -1})


if __name__ == "__main__":
    unittest.main()
