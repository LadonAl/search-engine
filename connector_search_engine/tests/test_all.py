# Copyright 2018 Simone Orsi - Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from unittest import mock

from odoo.exceptions import ValidationError
from odoo.tests import Form
from odoo.tools import mute_logger

from odoo.addons.queue_job.job import identity_exact
from odoo.addons.queue_job.tests.common import trap_jobs

from .common import TestBindingIndexBaseFake


class TestBindingIndex(TestBindingIndexBaseFake):
    def assert_index_called(self, calls, action, ids):
        self.assertEqual(
            calls, [{"index": self.se_index, "method": action, "args": ids}]
        )

    # TODO: the following `test_backend*` methods
    # should be splitted to a smaller test case.
    # ATM is not possible since the teardown of this class
    # is going to drop the fake models and make any subsequent test case fail.
    # We should find a way to run tear down at the end of ALL test cases.
    def test_backend_name(self):
        form = Form(self.env["se.backend"])
        form.name = "Á weird nämë plenty of CR@P!"
        # tech name normalized
        self.assertEqual(form.tech_name, "a_weird_name_plenty_of_cr_p")
        self.assertEqual(form.index_prefix_name, "a_weird_name_plenty_of_cr_p")
        form.tech_name = "better_name"
        form.index_prefix_name = "better_prefix"
        form.name = "My search backend"
        # name updated, tech names stay
        self.assertEqual(form.tech_name, "better_name")
        self.assertEqual(form.index_prefix_name, "better_prefix")

    def test_backend_create_tech_defaults(self):
        b1 = self.backend_model.create({"name": "Fake 1", "backend_type": "fake"})
        self.assertEqual(b1.tech_name, "fake_1")
        self.assertEqual(b1.index_prefix_name, "fake_1")
        b2 = self.backend_model.create(
            {"name": "Fake 2", "tech_name": "test2", "backend_type": "fake"}
        )
        self.assertEqual(b2.tech_name, "test2")
        self.assertEqual(b2.index_prefix_name, "test2")
        b3 = self.backend_model.create(
            {
                "name": "Fake 3",
                "tech_name": "test3",
                "index_prefix_name": "baz",
                "backend_type": "fake",
            }
        )
        self.assertEqual(b3.tech_name, "test3")
        self.assertEqual(b3.index_prefix_name, "baz")

    def test_index_name(self):
        self.assertEqual(self.se_index.name, "fake_se_contact_en_US")
        # control indexes' name via prefix tech name
        self.backend.index_prefix_name = "foo_baz"
        # TODO: not sure why this is needed here
        self.se_index.invalidate_recordset()
        self.assertEqual(self.se_index.name, "foo_baz_contact_en_US")
        self.se_index.lang_id = False
        self.se_index.invalidate_recordset()
        self.assertEqual(self.se_index.name, "foo_baz_contact")

    def test_index_custom_name(self):
        self.se_index.custom_tech_name = "something meaningful for me"
        self.assertEqual(
            self.se_index.name, "fake_se_something_meaningful_for_me_en_US"
        )

    def test_model_id_domain(self):
        result = self.se_index._model_id_domain()
        models = result[0][2]
        self.assertIn("res.partner", models)

    def test_index_record(self):
        self.assertEqual(self.partner_binding.state, "to_recompute")
        self.assertFalse(self.partner_binding.date_recomputed)

    def test_unindex_record(self):
        self.partner._remove_from_index(self.se_index)
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_remove_from_index_no_values(self):
        with self.assertRaisesRegex(ValueError, "Indexes are mandatory"):
            self.partner._remove_from_index(self.env["se.index"])

    def test_unlink_record(self):
        self.partner.unlink()
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_record_of_unlinked_record(self):
        self.assertEqual(self.partner_binding.record, self.partner)
        partner_id = self.partner.id
        self.partner.unlink()
        # the binding keeps the id, it is what must be deleted in the index
        self.assertEqual(self.partner_binding.res_id, partner_id)
        self.assertFalse(self.partner_binding.record)

    def test_archive_record(self):
        self.partner.active = False
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_archive_unarchive_record(self):
        self.partner.active = False
        self.assertEqual(self.partner_binding.state, "to_delete")
        # IT the binding is not yet deleted it's nice to keep it on unarchive
        self.partner.active = True
        self.assertEqual(self.partner_binding.state, "to_recompute")

    def test_unlink_record_then_batch_sync(self):
        partner_id = self.partner.id
        self.partner.unlink()
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.batch_sync()
            # the adapter must be asked to delete the id of the removed record
            self.assert_index_called(calls, "delete", [partner_id])
        self.assertFalse(self.partner_binding.exists())

    def test_unlink_several_records(self):
        partners = self.env["res.partner"].create([{"name": "Foo"}, {"name": "Bar"}])
        bindings = partners._add_to_index(self.se_index)
        partner_ids = partners.ids
        partners.unlink()
        self.assertEqual(bindings.mapped("state"), ["to_delete", "to_delete"])
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.batch_sync()
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["method"], "delete")
            self.assertCountEqual(calls[0]["args"], partner_ids)
        self.assertFalse(bindings.exists())

    def test_unlink_records_one_after_the_other(self):
        partners = self.env["res.partner"].create([{"name": "Foo"}, {"name": "Bar"}])
        bindings = partners._add_to_index(self.se_index)
        partner_ids = partners.ids
        partners[0].unlink()
        partners[1].unlink()
        self.assertEqual(bindings.mapped("state"), ["to_delete", "to_delete"])
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.batch_sync()
            self.assertEqual(len(calls), 1)
            self.assertCountEqual(calls[0]["args"], partner_ids)

    def test_archive_record_then_batch_sync(self):
        self.partner.active = False
        self.assertEqual(self.partner_binding.record_id, self.partner)
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.batch_sync()
            self.assert_index_called(calls, "delete", [self.partner.id])
        self.assertFalse(self.partner_binding.exists())

    def test_binding_of_deleted_record_can_be_displayed(self):
        partner_id = self.partner.id
        self.partner.unlink()
        binding = self.partner_binding
        binding.invalidate_recordset()
        self.assertFalse(binding.record_id)
        self.assertFalse(binding.record)
        self.assertEqual(binding.res_id, partner_id)
        # what the list and the form views of the binding ask for
        [values] = binding.web_read(
            {
                "res_model": {},
                "res_id": {},
                "record_id": {"fields": {"display_name": {}}},
                "state": {},
                "data_display": {},
            }
        )
        self.assertFalse(values["record_id"])
        self.assertEqual(values["res_id"], partner_id)
        self.assertEqual(values["state"], "to_delete")

    def test_recompute_does_not_cancel_deletion(self):
        for state in ("to_delete", "deleting"):
            self.partner_binding.state = state
            with trap_jobs() as trap:
                self.partner_binding.jobify_recompute_json()
                trap.assert_jobs_count(0)
            self.assertEqual(self.partner_binding.state, state)

    def test_recompute_all_bindings_does_not_cancel_deletion(self):
        self.partner_binding.state = "to_delete"
        with trap_jobs() as trap:
            self.se_index.recompute_all_binding()
            trap.assert_jobs_count(0)
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_recompute_only_bindings_not_to_delete(self):
        other = self.env["res.partner"].create({"name": "Foo"})
        other_binding = other._add_to_index(self.se_index)
        self.partner_binding.state = "to_delete"
        with trap_jobs() as trap:
            (self.partner_binding | other_binding).jobify_recompute_json()
            trap.assert_jobs_count(1)
            trap.assert_enqueued_job(
                other_binding.recompute_json,
                args=(),
                kwargs={"force_export": False},
            )
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_recompute_from_owner_of_deleted_record(self):
        partner_id = self.partner.id
        self.partner.unlink()
        binding = self.partner_binding.with_context(
            active_model="res.partner", active_ids=[partner_id]
        )
        with trap_jobs() as trap:
            binding.recompute_from_owner()
            trap.assert_jobs_count(0)
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_recompute_one_record(self):
        self.partner_binding.recompute_json()
        self.assertEqual(self.partner_binding.state, "to_export")
        self.assertEqual(self.partner_binding.get_export_data(), self.partner_expected)
        self.assertTrue(self.partner_binding.date_recomputed)

    def test_recompute_all_indexes(self):
        self.env["se.index"].recompute_all_index()
        self.assertEqual(self.partner_binding.get_export_data(), self.partner_expected)
        self.assertEqual(self.partner_binding.state, "to_export")
        self.assertTrue(self.partner_binding.date_recomputed)

    def test_recompute_and_export_all_binding(self):
        with mock.patch.object(type(self.se_index), "recompute_all_binding") as mocked:
            self.se_index.recompute_and_export_all_binding()
        mocked.assert_called_with(force_export=True)

    def test_force_batch_sync_with_not_exportable_binding(self):
        for state in ("to_recompute", "recomputing", "invalid_data", "recompute_error"):
            self.partner_binding.state = state
            with self.se_adapter.mocked_calls() as calls:
                self.se_index.force_batch_sync()
                self.assertEqual(calls, [])
                self.assertEqual(self.partner_binding.state, state)

    def test_force_batch_sync_with_exportable_binding(self):
        self.partner_binding.recompute_json()
        for state in ("done", "to_export", "exporting"):
            self.partner_binding.state = state
            with self.se_adapter.mocked_calls() as calls:
                self.se_index.force_batch_sync()
                self.assert_index_called(calls, "index", [self.partner_binding.data])
                self.assertEqual(self.partner_binding.state, "done")

    def test_force_batch_sync_with_to_delete_binding(self):
        self.partner_binding.state = "to_delete"
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.force_batch_sync()
            self.assert_index_called(calls, "delete", [self.partner.id])
            self.assertFalse(self.partner_binding.exists())

    def test_force_batch_sync_with_deleting_binding(self):
        self.partner_binding.state = "deleting"
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.force_batch_sync()
            self.assert_index_called(calls, "delete", [self.partner.id])
            self.assertFalse(self.partner_binding.exists())

    def test_batch_sync_not_exportable(self):
        for state in (
            "to_recompute",
            "recomputing",
            "invalid_data",
            "done",
            "deleting",
        ):
            self.partner_binding.state = state
            with self.se_adapter.mocked_calls() as calls:
                self.se_index.batch_sync()
                self.assertEqual(self.partner_binding.state, state)
                self.assertEqual(calls, [])

    def test_batch_sync_deletable(self):
        self.partner_binding.state = "to_delete"
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.batch_sync()
            self.assert_index_called(calls, "delete", [self.partner.id])
            self.assertFalse(self.partner_binding.exists())

    def test_batch_sync_exportable(self):
        self.partner_binding.state = "to_export"
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.batch_sync()
            self.assert_index_called(calls, "index", [self.partner_binding.data])
            self.assertEqual(self.partner_binding.state, "done")

    @mute_logger("odoo.addons.connector_search_engine.models.se_binding")
    def test_missing_record_to_recompute(self):
        # following case should not occure (as unlink will change the binding state)
        # but in case of weird action like sql delete we want to make it stronger
        self.partner_binding.state = "to_recompute"
        self.partner_binding.res_id = 999999999
        self.partner_binding.recompute_json()
        self.assertEqual(self.partner_binding.state, "to_delete")

    def test_clear_index(self):
        with self.se_adapter.mocked_calls() as calls:
            self.se_index.clear_index()
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["index"], self.se_index)
            self.assertEqual(calls[0]["method"], "clear")

    def test_recompute_json_with_error_solve(self):
        # If something was to check but it's now good,
        # the state should be back to normal
        self.partner_binding.state = "invalid_data"
        self.partner_binding.error = "Something wrong with data"
        self.partner_binding.recompute_json()
        self.assertEqual(self.partner_binding.state, "to_export")
        self.assertEqual(self.partner_binding.error, "")

    @mute_logger("odoo.addons.connector_search_engine.models.se_binding")
    def test_recompute_json_missing_record_key(self):
        with mock.patch.object(
            self.model_serializer, "serialize", return_value={"name": "Foo"}
        ):
            self.partner_binding.recompute_json()
            self.assertEqual(self.partner_binding.state, "invalid_data")
            self.assertEqual(
                self.partner_binding.error,
                "The key 'id' is missing in the data",
            )

    def test_life_cycle(self):
        self.partner_binding.state = "done"
        # we mark the partner to update
        self.partner._se_mark_to_update()
        self.assertEqual(self.partner_binding.state, "to_recompute")
        # we launch the job scheduled every 5 minutes to recompute
        # bindings to recompute
        with trap_jobs() as trap:
            self.se_index_model.generate_batch_recompute_per_index()
            trap.assert_jobs_count(2)
            trap.assert_enqueued_job(
                self.se_index.batch_recompute,
                args=(False,),
                kwargs={},
                properties={
                    "identity_key": identity_exact,
                },
            )
            trap.assert_enqueued_job(
                self.partner_binding.recompute_json,
                args=(),
                kwargs={},
            )
            trap.perform_enqueued_jobs()
        # the binding is now in to_export
        self.assertEqual(self.partner_binding.state, "to_export")

        # we launch the job scheduled every 5 minutes to sync bindings
        # with the search engine
        # In our case, the binding is in to_export, so it should be exported
        with trap_jobs() as trap:
            self.se_index_model.generate_batch_sync_per_index()
            trap.assert_jobs_count(2)
            trap.assert_enqueued_job(
                self.se_index.batch_sync,
                args=(False,),
                kwargs={},
                properties={
                    "identity_key": identity_exact,
                },
            )
            trap.assert_enqueued_job(
                self.partner_binding.export_record,
                args=(),
                kwargs={},
            )
            trap.perform_enqueued_jobs()

        # the binding is now in done
        self.assertEqual(self.partner_binding.state, "done")

        # if we unlink the partner, the binding should be deleted on the next
        # batch sync
        self.partner.unlink()

        # we launch the job scheduled every 5 minutes to sync bindings
        # with the search engine
        # In our case, the binding is in to_delete, so it should be deleted
        with trap_jobs() as trap:
            self.se_index_model.generate_batch_sync_per_index()
            trap.assert_jobs_count(2)
            trap.assert_enqueued_job(
                self.se_index.batch_sync,
                args=(False,),
                kwargs={},
                properties={
                    "identity_key": identity_exact,
                },
            )
            trap.assert_enqueued_job(
                self.partner_binding.delete_record,
                args=(),
                kwargs={},
            )
            trap.perform_enqueued_jobs()

        self.assertFalse(self.partner_binding.exists())

    def test_binding_ids_on_record(self):
        self.assertEqual(self.partner.se_binding_ids, self.partner_binding)
        self.partner_binding.unlink()
        self.assertFalse(self.partner.se_binding_ids)
        partner_binding = self.partner._add_to_index(self.se_index)
        self.assertEqual(self.partner.se_binding_ids, partner_binding)

    def test_binding_multi_backend_index(self):
        backend2 = self.backend_model.create(
            {"name": "Fake 2", "tech_name": "fake_se_2", "backend_type": "fake"}
        )
        index2_vals = self._prepare_index_values(backend2)
        index2_vals.update(
            {"name": "Partner Index 2", "lang_id": self.env.ref("base.lang_fr").id}
        )
        index2 = self.se_index_model.create(index2_vals)
        binding1 = self.partner._add_to_index(self.se_index)
        binding2 = self.partner._add_to_index(index2)
        bindings = binding1 | binding2
        self.assertEqual(self.partner.se_binding_ids, bindings)
        bindings.recompute_json()
        self.assertEqual(self.partner_binding.mapped("state"), ["to_export"])
        bindings.export_record()
        self.assertEqual(self.partner_binding.mapped("state"), ["done"])
        bindings.delete_record()
        self.assertFalse(self.partner_binding.exists())

    def test_binding_wrong_model(self):
        # Try to add a 'res.users' record to a 'res.partner' index
        user = self.env["res.users"].search([], limit=1)
        with self.assertRaisesRegex(
            ValidationError, "Binding model must be equal to the index model"
        ):
            user._add_to_index(self.se_index)

    def test_add_to_index_no_values(self):
        with self.assertRaisesRegex(ValueError, "Indexes are mandatory"):
            self.partner._add_to_index(self.env["se.index"])

    def test_index_config_as_str(self):
        config = self.env["se.index.config"].create(
            {"name": "foo", "body_str": '{"mappings": {"1":1}}'}
        )
        self.assertDictEqual(config.body, {"mappings": {"1": 1}})
        self.assertEqual(config.body_str, '{"mappings": {"1":1}}')

    def test_resynchronize_all_bindings(self):
        self.partners = self.env["res.partner"].create(
            [
                {"name": "Foo"},
                {"name": "Bar"},
            ]
        )
        self.partners._add_to_index(self.se_index)

        index_data = [{"id": p.id, "name": p.name} for p in self.partners]

        none_existing_partner_id = (
            self.env["res.partner"].search([], limit=1, order="id desc").id + 1
        )

        index_data += [
            {"id": none_existing_partner_id, "name": "I do not exist"},
            {"id": "wtf", "name": "id is not a integer"},
        ]

        with self.se_adapter.mocked_calls({"each": index_data}) as calls:
            self.se_index.resynchronize_all_bindings()

            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[1]["method"], "delete")
            self.assertEqual(calls[1]["args"], [none_existing_partner_id, "wtf"])

    def test_se_mark_to_update(self):
        self.partners = self.env["res.partner"].create(
            [
                {"name": "Foo"},
                {"name": "Bar"},
            ]
        )
        self.partners._add_to_index(self.se_index)

        # Now for some reason the first partner is removed from the index
        self.partners[0]._remove_from_index(self.se_index)

        # And something (like a write) trigger an "_se_mark_to_update"
        self.partners._se_mark_to_update()

        # We ensure that the binding is still in "to_delete"
        self.assertEqual(self.partners[0].se_binding_ids.state, "to_delete")
        self.assertEqual(self.partners[1].se_binding_ids.state, "to_recompute")
