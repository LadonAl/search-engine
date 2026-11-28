# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from pydantic import BaseModel

from odoo import fields, models

from odoo.addons.connector_search_engine.tools.serializer import ModelSerializer

from ..tools.serializer import PydanticModelSerializer


class FakeSchema(BaseModel):
    id: int
    name: str


class FakePydanticSerializer(PydanticModelSerializer):
    def get_model_class(self):
        return FakeSchema

    def serialize(self, record):
        return FakeSchema(id=record.id, name=record.name).model_dump()


class FakePlainSerializer(ModelSerializer):
    def serialize(self, record):
        return {"id": record.id}


class SeIndex(models.Model):
    _inherit = "se.index"  # pylint: disable=consider-merging-classes-inherited

    serializer_type = fields.Selection(
        selection_add=[
            ("fake_pydantic", "Fake pydantic"),
            ("fake_plain", "Fake plain"),
        ],
        ondelete={"fake_pydantic": "cascade", "fake_plain": "cascade"},
    )

    def _get_serializer(self):
        if self.serializer_type == "fake_pydantic":
            return FakePydanticSerializer()
        if self.serializer_type == "fake_plain":
            return FakePlainSerializer()
        return super()._get_serializer()
