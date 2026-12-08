import unittest
from decimal import Decimal
from app.modules.allocation.domain import (Allocation, BusinessLine, Currency, DomainError,
    Invoice, InvoiceLine, Project, split_line_by_ratio, validate_allocations)


class AllocationDomainTests(unittest.TestCase):
    def setUp(self):
        self.cny = Currency("CNY", 2)
        self.p1 = Project("p1", "P-001", "entity-1", BusinessLine.COFFEE)
        self.p2 = Project("p2", "P-002", "entity-1", BusinessLine.EXHIBITION)
        self.projects = {"p1": self.p1, "p2": self.p2}
        self.line = InvoiceLine("line1", "100.00", "13.00", "113.00", "0.13")
        self.invoice = Invoice("i1", "entity-1", self.cny, (self.line,))

    def test_split_two_projects_and_exact_reconciliation(self):
        parts = split_line_by_ratio(self.line, self.cny, [(self.p1, "0.333333"), (self.p2, "0.666667")])
        validate_allocations(self.invoice, parts, self.projects)
        self.assertEqual(sum(Decimal(p.gross) for p in parts), Decimal("113.00"))

    def test_mixed_rates_are_validated_per_line(self):
        other = InvoiceLine("line2", "40.00", "2.40", "42.40", "0.06")
        invoice = Invoice("i1", "entity-1", self.cny, (self.line, other))
        parts = split_line_by_ratio(self.line, self.cny, [(self.p1, "1")]) + split_line_by_ratio(other, self.cny, [(self.p2, "1")])
        validate_allocations(invoice, parts, self.projects)
        with self.assertRaises(DomainError): validate_allocations(invoice, parts[:1], self.projects)

    def test_rejects_project_outside_entity_or_business(self):
        wrong = Project("p2", "P-002", "other", BusinessLine.EXHIBITION)
        parts = split_line_by_ratio(self.line, self.cny, [(self.p2, "1")])
        with self.assertRaises(DomainError): validate_allocations(self.invoice, parts, {"p2": wrong})
        forged = Allocation("line1", BusinessLine.COFFEE, "p2", "100.00", "13.00", "113.00")
        with self.assertRaises(DomainError): validate_allocations(self.invoice, [forged], self.projects)

    def test_currency_precision_and_float_rejected(self):
        for invalid in ("0.001", 0.1, "NaN", "Infinity"):
            with self.assertRaises(DomainError): self.cny.money(invalid)
        jpy = Currency("JPY", 0)
        with self.assertRaises(DomainError): jpy.money("1.01")

    def test_credit_line_uses_negative_amounts(self):
        line = InvoiceLine("red", "-10.00", "-1.30", "-11.30", "0.13")
        invoice = Invoice("red-invoice", "entity-1", self.cny, (line,))
        validate_allocations(invoice, split_line_by_ratio(line, self.cny, [(self.p1, "0.5"), (self.p2, "0.5")]), self.projects)
        with self.assertRaises(DomainError):
            validate_allocations(invoice, [Allocation("red", BusinessLine.COFFEE, "p1", "10.00", "1.30", "11.30")], self.projects)

    def test_rounding_remainder_preserves_totals(self):
        line = InvoiceLine("small", "0.01", "0.01", "0.02", "0.13")
        invoice = Invoice("i", "entity-1", self.cny, (line,))
        parts = split_line_by_ratio(line, self.cny, [(self.p1,"0.5"),(self.p2,"0.5")])
        validate_allocations(invoice, parts, self.projects)
        self.assertEqual(parts[-1].gross, "0.00")

    def test_many_targets_never_reverse_rounding_remainder(self):
        line = InvoiceLine("small", "0.02", "0.00", "0.02", "0")
        invoice = Invoice("i", "entity-1", self.cny, (line,))
        parts = split_line_by_ratio(line, self.cny, [(self.p1,"0.25"),(self.p2,"0.25"),(self.p1,"0.25"),(self.p2,"0.25")])
        validate_allocations(invoice, parts, self.projects)
        self.assertTrue(all(Decimal(part.net) >= 0 for part in parts))

    def test_incomplete_and_invalid_ratio_rejected(self):
        with self.assertRaises(DomainError): split_line_by_ratio(self.line, self.cny, [(self.p1,"0.4"),(self.p2,"0.5")])
        with self.assertRaises(DomainError): validate_allocations(self.invoice, [], self.projects)
        dishonest = [Allocation("line1", BusinessLine.COFFEE, "p1", "90.00", "11.70", "101.70", "0.5"),
                     Allocation("line1", BusinessLine.EXHIBITION, "p2", "10.00", "1.30", "11.30", "0.5")]
        with self.assertRaises(DomainError): validate_allocations(self.invoice, dishonest, self.projects)


if __name__ == "__main__": unittest.main()
