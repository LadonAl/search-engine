# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo.tests import TransactionCase

from odoo.addons.connector_search_engine.tests.common import load_fake_models


class TestSeIndexPydantic(TransactionCase):
    def setUp(self):
        super().setUp()
        from .models import FakeSchema, SeIndex

        load_fake_models(self, SeIndex)
        self.schema = FakeSchema.model_json_schema()

    def _index(self, serializer_type):
        return self.env["se.index"].new({"serializer_type": serializer_type})

    def test_pydantic_serializer(self):
        index = self._index("fake_pydantic")
        self.assertTrue(index.is_pydantic_serializer)
        self.assertEqual(index.record_json_schema, self.schema)
        self.assertEqual(
            index.record_json_schema_str, json.dumps(self.schema, indent=2)
        )

    def test_other_serializer(self):
        index = self._index("fake_plain")
        self.assertFalse(index.is_pydantic_serializer)
        self.assertFalse(index.record_json_schema)
        self.assertEqual(index.record_json_schema_str, "")
