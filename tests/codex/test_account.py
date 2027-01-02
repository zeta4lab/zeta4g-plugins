"""The native account setting and local opt-out are independent."""
import unittest

from tests.autosave import approved, setup_pair


class Account(unittest.TestCase):
    def setUp(self):
        self.x, self.c = setup_pair(self)

    def test_show_account_link_is_read_only(self):
        for client in (self.x, self.c):
            url = client.configure("--account").splitlines()[-1]
            self.assertTrue(url.startswith("https://") and url.endswith("/oauth/personal-autosave"))
            client.configure("--account", "--apply", ok=False)
            self.assertFalse(client.store.exists())

    def test_local_opt_out_and_restore_inheritance(self):
        for client in (self.x, self.c):
            client.configure("--disable", "--apply")
            client.begin()
            client.access()
            self.assertNotIn("work", client.lab.state())
            client.configure("--inherit", "--apply")
            approved(client)
