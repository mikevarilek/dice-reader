import unittest
import numpy as np
from PIL import Image

from train_locator import Locator, Sampler


class LocatorTests(unittest.TestCase):
    def test_dense_training_patch_correspondence(self):
        rng = np.random.default_rng(4)
        image = rng.normal(size=(1,80,96,3)).astype("f")
        for near in (False,True):
            network = Locator(rng,near)
            result = network.dense(image)
            self.assertEqual(result.shape,(1,3,5,7 if near else 6))
            for x,y in [(0,0),(3,1),(4,2)]:
                patch=image[:,8*y:8*y+64,8*x:8*x+64]
                np.testing.assert_allclose(network.forward(patch),result[:,y,x],atol=.0001)

    def test_lookalike_and_covered_die_have_distinct_labels(self):
        image = Image.new("RGB",(96,96),"black")
        box = [21,20,46,45]
        rows = [dict(size=image.size, boxes=boxes,negatives=negatives,blocked=blocked,file="test")
                for boxes,negatives,blocked in [([],[],[]),([],[box],[]),([box],[],[True])]]
        sampler = Sampler(rows,[image]*3,734)
        for kind,expected in enumerate([(0,0,0),(1,0,0),(0,0,0),(1,1,1)]):
            _,y = sampler.sample(kind)
            self.assertEqual((y[0],y[5],y[6]),expected)
        rng=np.random.default_rng(2)
        x,y=sampler.batch(12,rng)
        for near in (False, True):
            model=Locator(rng,near)
            model.train_batch(x,y,1,.001)
            self.assertTrue(np.isfinite(model.forward(x)).all())


if __name__=="__main__":
    unittest.main()
