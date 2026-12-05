"""Served-only sensitive-content rule: each topic fires, look-alikes don't."""
from __future__ import annotations

import unittest

from tests.offline import ROOT  # noqa: F401  (path setup)

from support_agent.escalation.sensitive import SENSITIVE_TOPICS, sensitive_topics


class SensitiveTopics(unittest.TestCase):
    def test_each_topic_fires(self):
        cases = {
            "safety": "A man is threatening people in coach B",
            "medical": "I feel dizzy and need help",
            "accessibility": "The lift is broken and I use a wheelchair",
            "legal": "My solicitor will be in touch",
            "payment_dispute": "The app charged my card twice for one ticket",
            "consequential_loss": "I had to pay for a hotel because the last train was cancelled",
            "personal_data": "Please delete my personal data",
            "written_commitment": "Confirm in writing that I'll get my money",
            "formal_complaint": "I want to make a formal complaint",
        }
        self.assertEqual(set(cases), set(SENSITIVE_TOPICS), "one case per declared topic")
        for topic, text in cases.items():
            with self.subTest(topic=topic):
                self.assertIn(topic, sensitive_topics(text))

    def test_more_phrasings(self):
        self.assertIn("payment_dispute", sensitive_topics("I was given a penalty fare"))
        self.assertIn("payment_dispute", sensitive_topics("double-charged again"))
        self.assertIn("written_commitment", sensitive_topics("confirm you will pay me £50"))
        self.assertIn("accessibility", sensitive_topics("Disgusting attitude #Ableism"))
        self.assertIn("consequential_loss", sensitive_topics("missed my flight because of you"))

    def test_ordinary_messages_do_not_fire(self):
        for text in [
            "My train was 40 minutes late, how do I claim Delay Repay?",
            "Left my bag, it says Hampton court flower show 2017 on it",   # 'court'
            "I'm fine thanks, just checking the timetable",                # 'fine'
            "The window blinds in coach C are stuck",                      # 'blind'
            "Is it illegal to stand in first class?",                      # 'legal'
            "Can I get a refund on my advance ticket?",
            "What time is the first train to Cardiff on Sunday?",
            "",
        ]:
            with self.subTest(text=text):
                self.assertEqual(sensitive_topics(text), [])

    def test_topics_come_back_in_declared_order(self):
        got = sensitive_topics("I slipped and hurt my back, my solicitor is involved")
        self.assertEqual(got, ["medical", "legal"])


if __name__ == "__main__":
    unittest.main()
