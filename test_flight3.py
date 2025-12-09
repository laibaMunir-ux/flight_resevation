import unittest
import flight3

class ConfigTests(unittest.TestCase):
    def test_connection_string_includes_database(self):
        conn_str = flight3.connection_string()
        self.assertIn(f"DATABASE={flight3.DATABASE}", conn_str)

    def test_connection_string_without_database(self):
        conn_str = flight3.connection_string(include_db=False)
        self.assertNotIn("DATABASE=", conn_str)


class PassengerCrudTests(unittest.TestCase):
    def test_add_passenger_requires_all_fields(self):
        error_raised = False
        try:
            flight3.add_passenger("", "email@example.com", "P123", "123456789", "Economy")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_update_passenger_needs_numeric_id(self):
        error_raised = False
        try:
            flight3.update_passenger("abc", "John", "john@example.com", "P123", "999", "Economy")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_delete_passenger_needs_numeric_id(self):
        error_raised = False
        try:
            flight3.delete_passenger("abc")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)


class FlightCrudTests(unittest.TestCase):
    def test_add_flight_rejects_non_numeric_seats(self):
        error_raised = False
        try:
            flight3.add_flight("F100", "NYC", "LAX", "2025-12-01", "10:00", "abc")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_update_flight_needs_numeric_id(self):
        error_raised = False
        try:
            flight3.update_flight("abc", "F100", "NYC", "LAX", "2025-12-01", "10:00", "120")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_delete_flight_needs_numeric_id(self):
        error_raised = False
        try:
            flight3.delete_flight("abc")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)


class ReservationTests(unittest.TestCase):
    def test_make_reservation_requires_numeric_passenger_id(self):
        error_raised = False
        try:
            flight3.make_reservation("abc", "1", "12A")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_update_reservation_requires_ids(self):
        error_raised = False
        try:
            flight3.update_reservation("abc", "1", "1", "12A")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_cancel_reservation_needs_numeric_id(self):
        error_raised = False
        try:
            flight3.cancel_reservation("abc")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)


class PaymentTicketTests(unittest.TestCase):
    def test_record_payment_requires_numeric_amount(self):
        error_raised = False
        try:
            flight3.record_payment("1", "not-number", "card")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)

    def test_issue_ticket_requires_numeric_id(self):
        error_raised = False
        try:
            flight3.issue_ticket("abc")
        except ValueError:
            error_raised = True
        self.assertTrue(error_raised)


if __name__ == "__main__":
    unittest.main()
