import sys
from pathlib import Path
import unittest

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).parent/'src'))
    suite=unittest.defaultTestLoader.discover('tests')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
