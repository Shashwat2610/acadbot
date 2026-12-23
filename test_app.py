import os
import tempfile
import unittest
from datetime import timedelta

# Test settings, set before the app is imported so real data is never touched
_tmp = tempfile.TemporaryDirectory()
os.environ.pop("DATABASE_URL", None)  # tests never touch a real database
os.environ.update(SECRET_KEY="test",
                  DATABASE_PATH=os.path.join(_tmp.name, "test.db"))

import clock
import storage
from app import app, get_response


class Matching(unittest.TestCase):
    def test_questions_reach_the_right_topic(self):
        cases = {
            "When is the semester exam?": "exam_schedule",
            "What is the attendance rule?": "attendance",
            "How do I apply for admission?": "admission",
            "What is the fee structure?": "fees",
            "BMS sem 3 subjects": "bms_sem3",
            "what is the weather": "invalid",
        }
        for question, topic in cases.items():
            with self.subTest(question=question):
                self.assertEqual(get_response(question)[1], topic)

    def test_fee_answer_is_limited_to_what_was_asked(self):
        reply = get_response("TY B.Sc. IT fees")[0]
        self.assertIn("51,495", reply)
        self.assertNotIn("53,510", reply)
        self.assertNotIn("BMS", reply)


class Server(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_chat_is_saved_and_can_be_cleared(self):
        self.client.post("/chat", json={"message": "fees"})
        self.assertEqual(len(self.client.get("/history").get_json()["history"]), 2)
        self.client.post("/clear")
        self.assertEqual(self.client.get("/history").get_json()["history"], [])

    def test_public_analytics_has_no_question_text(self):
        self.client.post("/chat", json={"message": "private words zzqq"})
        self.assertEqual(self.client.get("/analytics").status_code, 200)
        self.assertNotIn("zzqq", self.client.get("/api/analytics").get_data(as_text=True))

    def test_bad_feedback_is_rejected(self):
        for body in ([1], {"vote": "up", "intent": []}):
            self.assertEqual(self.client.post("/feedback", json=body).status_code, 400)

    def test_ty_means_third_year_in_study_questions(self):
        self.assertEqual(get_response("TY IT syllabus")[1], "bscit_sem5")
        self.assertEqual(get_response("ty")[1], "thanks")

    def test_chat_survives_a_damaged_or_deleted_database(self):
        def corrupt():
            with open(storage.DB_PATH, "wb") as file:
                file.write(b"garbage" * 100)

        for damage in (lambda: os.remove(storage.DB_PATH), corrupt):
            damage()
            self.assertEqual(self.client.post("/chat", json={"message": "fees"}).status_code, 200)
            self.assertEqual(self.client.get("/api/analytics").status_code, 200)

    def test_clock_is_india_time(self):
        self.assertEqual(clock.now().utcoffset(), timedelta(hours=5, minutes=30))


if __name__ == "__main__":
    unittest.main()
