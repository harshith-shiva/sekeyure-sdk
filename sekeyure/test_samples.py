import numpy as np

from database import store_sample


USER_ID = "test_user_001"


vectors = [
    np.array([0.10, 0.11, 0.09, 0.10,
              0.20, 0.21, 0.19,
              0.20, 0.19, 0.21,
              0.10, 0.11, 0.09]),

    np.array([0.11, 0.10, 0.10, 0.09,
              0.21, 0.20, 0.20,
              0.19, 0.20, 0.21,
              0.11, 0.10, 0.10]),

    np.array([0.09, 0.10, 0.11, 0.10,
              0.19, 0.20, 0.21,
              0.20, 0.21, 0.19,
              0.10, 0.09, 0.11]),

    np.array([0.10, 0.10, 0.10, 0.11,
              0.20, 0.19, 0.21,
              0.21, 0.20, 0.20,
              0.10, 0.11, 0.10]),

    np.array([0.11, 0.09, 0.10, 0.10,
              0.20, 0.21, 0.20,
              0.19, 0.20, 0.21,
              0.09, 0.10, 0.11]),
]


for i, vector in enumerate(vectors):

    sample_id = store_sample(
        USER_ID,
        vector,
        trusted=True
    )

    print(f"Stored sample {i + 1}, ID = {sample_id}")