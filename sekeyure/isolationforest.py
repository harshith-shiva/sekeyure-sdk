import numpy as np
from sklearn.ensemble import IsolationForest

from database import (
    load_trusted_vectors,
    save_model,
    load_model
)


class IsolationForestDetector:

    def __init__(
        self,
        user_id: str,
        n_estimators: int = 100,
        contamination: str = "auto",
        random_state: int = 42
    ):
        self.user_id = user_id

        self.n_estimators = n_estimators
        self.contamination = contamination
        self.random_state = random_state

        self.model = None

    def train(self):
        """
        Train Isolation Forest using all trusted samples
        belonging to this user.
        """

        vectors = load_trusted_vectors(self.user_id)

        if vectors is None or len(vectors) == 0:
            raise ValueError(
                f"No trusted samples found for user "
                f"{self.user_id}"
            )

        vectors = np.asarray(vectors, dtype=float)

        self.model = IsolationForest(
            n_estimators=self.n_estimators,
            contamination=self.contamination,
            random_state=self.random_state
        )

        self.model.fit(vectors)

        save_model(
            self.user_id,
            self.model,
            len(vectors)
        )

        print(
            f"Isolation Forest trained using "
            f"{len(vectors)} trusted samples."
        )

    def load(self):
        """
        Load the previously trained Isolation Forest
        from the database.
        """

        model_data = load_model(
            self.user_id,
            "isolation_forest"
        )

        if model_data is None:
            return False

        self.model = model_data["model"]

        return True

    def score(self, vector):
        """
        Return the Isolation Forest decision score
        for a feature vector.
        """

        if self.model is None:

            if not self.load():
                raise ValueError(
                    f"No Isolation Forest model found "
                    f"for user {self.user_id}"
                )

        vector = np.asarray(vector, dtype=float)

        if vector.ndim == 1:
            vector = vector.reshape(1, -1)

        score = self.model.decision_function(vector)

        return float(score[0])

    def predict(self, vector):
        """
        Return sklearn's prediction:

        +1 → inlier
        -1 → anomaly
        """

        if self.model is None:

            if not self.load():
                raise ValueError(
                    f"No Isolation Forest model found "
                    f"for user {self.user_id}"
                )

        vector = np.asarray(vector, dtype=float)

        if vector.ndim == 1:
            vector = vector.reshape(1, -1)

        prediction = self.model.predict(vector)

        return int(prediction[0])


if __name__ == "__main__":

    USER_ID = "test_user_001"

    detector = IsolationForestDetector(USER_ID)

    try:

        detector.train()

        print("\n========================================")
        print("     ISOLATION FOREST READY")
        print("========================================")

        print("User:", USER_ID)
        print("Estimators:", detector.n_estimators)

    except ValueError as e:

        print("Could not train Isolation Forest:")
        print(e)