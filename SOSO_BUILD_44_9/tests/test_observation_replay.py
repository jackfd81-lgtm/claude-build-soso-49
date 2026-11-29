"""Native Suit/CRAM-PU regression for the Build 44.3 observation replay patch."""
import secrets
import tempfile
import unittest
from pathlib import Path

from build040_runtime.investigation import Investigation, case_block_id
from build040_runtime.memory_config import EXPERIMENTAL_MEMORY_CONFIGS
from build040_runtime.standalone import local_runtime


def reading(second, value=20, **fields):
    return {
        "source": "video:red-color-detector",
        "subject": "video:red-circle",
        "predicate": "state",
        "event": f"2026-01-02T00:00:{second:02d}+00:00",
        "value": value,
        **fields,
    }


def execute(current, priors):
    admin, agent = secrets.token_hex(24), "L01"
    with tempfile.TemporaryDirectory() as directory, local_runtime(Path(directory), admin) as (ctrl, closet, _):
        addresses = {case_block_id(0), *(1000 + i for i in range(len(priors)))}
        for address in addresses:
            ctrl.register_block_owner(address, agent, admin)
        closet.suit.authorize_agent(agent, {"task.run", "memory.read", "memory.write"}, allowed_block_ids=addresses)
        inv = Investigation(closet, agent, memory_config=EXPERIMENTAL_MEMORY_CONFIGS["direct"])
        case = inv.start_case("video-case", mode="lower_only", goal="Compare video positions",
                              scope=["video:red-circle"])
        refs = []
        for i, prior in enumerate(priors):
            index = 1000 + i
            record_id = f"video-prior-{i}"
            payload = dict(prior, content=record_id, kind="reading", record_id=record_id)
            closet.suit.execute_memory_write(agent, "BIG49", index, payload, bucket="cognitive")
            stored = closet.suit.execute_memory_read(agent, "BIG49", index)
            refs.append({"family": "BIG49", "local_index": index, "record_id": record_id,
                         "expected_revision": stored["revision"]})
        case["inputs"]["prior_records"] = refs
        result = inv.execute_mode("video-case", observations=[current])
        return result, result["inputs"]["accepted_rows"], result["memory_accesses"]


class ObservationReplayTests(unittest.TestCase):
    def test_distinct_event_same_value_retains_both_and_exact_provenance(self):
        case, rows, accesses = execute(reading(7), [reading(5)])
        self.assertEqual({row["event"] for row in rows}, {reading(5)["event"], reading(7)["event"]})
        self.assertEqual(len(rows), 2)
        self.assertNotIn("retrieved_from", rows[0])
        self.assertEqual(rows[1]["retrieved_from"]["revision"], accesses[0]["revision"])
        self.assertEqual(rows[1]["retrieved_from"]["txid"], accesses[0]["txid"])
        self.assertEqual(case["decision"]["status"], "SUPPORTED")

    def test_exact_replay_drops_duplicate(self):
        frame = reading(7, observation_id="frame-3048")
        _, rows, accesses = execute(frame, [frame])
        self.assertEqual([row["observation_id"] for row in rows], ["frame-3048"])
        self.assertEqual(accesses[0]["application"]["rule"], "duplicate_skipped")

    def test_equal_event_with_two_observation_ids_is_not_replay(self):
        _, rows, _ = execute(reading(7, observation_id="current"), [reading(7, observation_id="prior")])
        self.assertEqual({row["observation_id"] for row in rows}, {"prior", "current"})

    def test_undated_prior_retains_missing_event(self):
        prior = reading(5)
        del prior["event"]
        _, rows, _ = execute(reading(7), [prior])
        self.assertIsNone(rows[1]["event"])

    def test_raw_input_cannot_supply_retrieval_provenance(self):
        current = reading(7, retrieved_from={"txid": "unverified"})
        _, rows, _ = execute(current, [reading(5)])
        self.assertNotIn("retrieved_from", rows[0])


if __name__ == "__main__":
    unittest.main()
