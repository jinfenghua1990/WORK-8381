import unittest

from app.core.health import health


class HealthTest(unittest.TestCase):
    def test_health_identifies_local_foundation(self):
        self.assertEqual(health(), {
            "status": "ok", "service": "work-os-api", "mode": "local-foundation"
        })


if __name__ == "__main__":
    unittest.main()
