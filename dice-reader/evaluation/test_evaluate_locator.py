import unittest
from box_matching import match_boxes
from evaluate_locator import score


class DetectionTest(unittest.TestCase):
    def test_capture_and_release_match_the_same_fractional_boxes(self):
        truth = [{"die_xywh": [0.25, 0, 3.25, 2]}, {"die_xywh": [6.25, 0, 3.25, 2]}]
        # Both duplicates reach exactly 0.5. The third box is just below it.
        boxes = [[0, 0, 2, 2], [0, 0, 2, 2], [6, 0, 1.99, 2]]
        for key in ("box", "die_xywh"):
            predictions = [{key: box} for box in boxes]
            self.assertEqual(match_boxes(truth, predictions, prediction_key=key), {0: 1})

    def test_count_is_not_a_box(self):
        r,_=score(dict(expected_count=1,dice=[],reject_roll=True),
                  dict(predictions=[],issue="",Total=None))
        self.assertEqual((r["negative"],r["miss"]),(1,0))

    def test_wrong_location_duplicate_and_blocked_roll(self):
        die=dict(die_xywh=[10,10,60,60],dice_type="d6",value=1)
        read=dict(box=die["die_xywh"],Sides=6,Guess=1,Accepted=True)
        result=dict(predictions=[read,read],Total=2,issue="")
        truth=dict(dice=[die,dict(die,die_xywh=[100,100,60,60])])
        r,_=score(truth,result)
        self.assertEqual((r["miss"],r["extra"],r["exact"],r["wrong"]),(1,1,0,1))
        r,_=score(dict(truth,reject_roll=True),result)
        self.assertEqual((r["unsafe_total"],r["positive"]),(1,0))

    def test_unreadable_incomplete_face(self):
        die=dict(die_xywh=[0,0,50,50],dice_type="d12",value=4,readable=False)
        r,_=score(dict(dice=[die],reject_roll=True),dict(predictions=[],Total=None,issue="edge"))
        self.assertEqual((r["incomplete"],r["unsafe_total"],r["miss"]),(1,0,1))


if __name__=="__main__":
    unittest.main()
