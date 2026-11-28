# Copyright 2025 Akretion (https://www.akretion.com).
# @author Sébastien BEAU <sebastien.beau@akretion.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import warnings
from unittest.mock import patch

from odoo.exceptions import UserError

from odoo.addons.connector_search_engine.tests.common import (
    CommonTestAdapter,
    TestBindingIndexBase,
    load_xml,
)

from ..tools.adapter import TypesenseAdapter

# NOTE: if you need to refresh tests, you can fire up an Typesense instance
# using `docker-compose.typesense.example.yml` in this same folder.
# If you are not running in a docker env, you'll need to add an alias
# in /etc/hosts to make "typesense" name point to 127.0.0.1


class LoadDemoBackend:
    """Demo data is not installed in tests: load the backend the tests use.

    It must sit between ``CommonTestAdapter`` and ``TestBindingIndexBase`` so
    that the record exists when ``CommonTestAdapter`` looks it up.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        load_xml(cls.env, "connector_typesense", "demo/backend_demo.xml")


class TestConnectorTypesense(CommonTestAdapter, LoadDemoBackend, TestBindingIndexBase):
    _backend_xml_id = "connector_typesense.backend_1"
    allow_inherited_tests_method = True

    def setUp(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            super().setUp()

    @classmethod
    def _se_index_config(cls):
        return {
            "name": "my_config",
            "body": {"fields": [{"name": "name", "type": "string"}]},
        }

    def _update_schema(self, fields):
        self.se_index.config_id.write({"body": {"fields": fields}})
        self.adapter.settings()

    def _assert_fields_in_schema(self, expected_fields):
        res = self.adapter._ts_client.collections[self.adapter._index_name].retrieve()
        fields = [x["name"] for x in res["fields"]]
        fields.sort()
        expected_fields.sort()
        self.assertEqual(expected_fields, fields)

    def test_update_schema(self):
        self.adapter.settings()
        self._assert_fields_in_schema(["name"])

        self._update_schema([{"name": "title", "type": "string"}])
        # Only adding field are supported so the name is still here
        self._assert_fields_in_schema(["title", "name"])

    def test_index_adapter_reindex(self):
        with self.assertRaisesRegex(UserError, "not needed"):
            self.adapter.reindex()


class TestTypesenseIndexErrors(LoadDemoBackend, TestBindingIndexBase):
    """The client is mocked: no request is sent to a Typesense server."""

    def test_index_reports_number_of_failed_records(self):
        backend = self.env.ref("connector_typesense.backend_1")
        se_index = self.se_index_model.create(self._prepare_index_values(backend))
        results = [
            {"success": True},
            {"success": False, "error": "bad record", "document": "{}"},
            {"success": True},
        ]
        records = [{"id": 1}, {"id": 2}, {"id": 3}]
        with patch.object(TypesenseAdapter, "_get_ts_client") as get_client:
            documents = get_client.return_value.collections.__getitem__.return_value
            documents.documents.import_.return_value = results
            with self.assertRaisesRegex(UserError, r"nbr errors: 1, total: 3"):
                se_index.se_adapter.index(records)
