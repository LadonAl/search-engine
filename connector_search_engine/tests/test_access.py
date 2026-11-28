# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import TransactionCase, new_test_user

OPERATIONS = ("read", "write", "create", "unlink")

# model: (operations of the user group, operations of the manager group)
EXPECTED_ACCESS = {
    "se.backend": ("read", OPERATIONS),
    "se.index": ("read", OPERATIONS),
    "se.binding": ("read", OPERATIONS),
    "se.index.config": ((), OPERATIONS),
    "se.binding.state.updater": ((), OPERATIONS),
}


class TestSearchEngineAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env,
            login="se_user",
            groups="base.group_user,connector_search_engine"
            ".group_connector_search_engine_user",
        )
        cls.manager = new_test_user(
            cls.env,
            login="se_manager",
            groups="base.group_user,connector_search_engine"
            ".group_connector_search_engine_manager",
        )
        cls.other = new_test_user(cls.env, login="se_other", groups="base.group_user")

    def _assert_access(self, user, allowed_by_model):
        for model, allowed in allowed_by_model.items():
            for operation in OPERATIONS:
                self.assertEqual(
                    self.env[model].with_user(user).has_access(operation),
                    operation in allowed,
                    f"{user.login} {operation} on {model}",
                )

    def test_user_group(self):
        self._assert_access(
            self.user, {model: access[0] for model, access in EXPECTED_ACCESS.items()}
        )

    def test_manager_group(self):
        self._assert_access(
            self.manager,
            {model: access[1] for model, access in EXPECTED_ACCESS.items()},
        )

    def test_internal_user_without_group(self):
        self._assert_access(self.other, {model: () for model in EXPECTED_ACCESS})
