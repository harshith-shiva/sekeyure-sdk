import numpy as np

from profile import UserProfile

class MahalanobisDetector:

    def __init__(self, user_id: str, regularization: float = 1e-6):
        self.user_id = user_id
        self.regularization = regularization

        self.mean = None
        self.covariance = None
        self.inverse_covariance = None

    def load_profile(self):
        """
        Load the user's Gaussian profile and prepare
        the inverse covariance matrix.
        """

        profile = UserProfile(self.user_id)

        if not profile.load():
            raise ValueError(
                f"No Gaussian profile found for user "
                f"{self.user_id}"
            )

        self.mean = profile.mean
        self.covariance = profile.covariance

        # Regularize covariance matrix
        #
        # Σ' = Σ + λI
        #
        # This prevents problems when Σ is singular
        # or nearly singular.

        dimension = len(self.mean)

        regularized_covariance = (
            self.covariance
            + self.regularization * np.eye(dimension)
        )

        self.inverse_covariance = np.linalg.pinv(
            regularized_covariance
        )

    def score(self, vector):
        """
        Calculate Mahalanobis distance between
        the given feature vector and the user's profile.

        Returns:
            Mahalanobis distance
        """

        if self.mean is None:
            self.load_profile()

        vector = np.asarray(vector, dtype=float)

        # Make sure the feature vector has the
        # same number of features as the profile.
        if vector.shape != self.mean.shape:
            raise ValueError(
                f"Feature dimension mismatch. "
                f"Expected {self.mean.shape[0]}, "
                f"got {vector.shape[0]}"
            )

        difference = vector - self.mean

        distance_squared = (
            difference.T
            @ self.inverse_covariance
            @ difference
        )

        # Numerical errors can sometimes produce
        # a tiny negative value such as -0.00000001.
        distance_squared = max(
            float(distance_squared),
            0.0
        )

        distance = np.sqrt(distance_squared)

        return distance

    def is_anomaly(self, vector, threshold: float):
        """
        Determine whether a feature vector is anomalous.

        Returns:
            True  -> anomalous
            False -> normal
        """

        distance = self.score(vector)

        return distance > threshold

    def get_profile(self):
        """
        Return the profile currently being used
        by the detector.
        """

        if self.mean is None:
            self.load_profile()

        return {
            "mean": self.mean,
            "covariance": self.covariance,
            "inverse_covariance": self.inverse_covariance
        }
    



