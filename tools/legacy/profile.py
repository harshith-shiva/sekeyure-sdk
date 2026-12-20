
import numpy as np

from database import (
    load_trusted_vectors,
    save_gaussian_profile,
    get_trusted_sample_count
)


class UserProfile:

    def __init__(self, user_id: str):
        self.user_id = user_id

        self.mean = None
        self.covariance = None
        self.sample_count = 0

    # ========================================================
    # TRAIN PROFILE FROM TRUSTED SAMPLES
    # ========================================================

    def train(self):
        """
        Build the Gaussian profile from all trusted samples
        belonging to this user.

        Calculates:
            mean vector (μ)
            covariance matrix (Σ)
        """

        vectors = load_trusted_vectors(self.user_id)

        if vectors is None or len(vectors) == 0:
            raise ValueError(
                f"No trusted samples found for user "
                f"{self.user_id}"
            )

        self.sample_count = len(vectors)

        # Mean of every feature across all samples
        self.mean = np.mean(vectors, axis=0)

        # Covariance between features
        self.covariance = np.cov(
            vectors,
            rowvar=False
        )

        # Save the profile to the database
        save_gaussian_profile(
            self.user_id,
            self.mean,
            self.covariance,
            self.sample_count
        )

    # ========================================================
    # LOAD EXISTING PROFILE
    # ========================================================

    def load(self):
        """
        Load an existing Gaussian profile from the database.
        """

        from database import load_gaussian_profile

        profile = load_gaussian_profile(self.user_id)

        if profile is None:
            return False

        self.mean = profile["mean_vector"]
        self.covariance = profile["covariance"]
        self.sample_count = profile["sample_count"]

        return True

    # ========================================================
    # UPDATE PROFILE
    # ========================================================

    def update(self):
        """
        Recalculate the Gaussian profile using all currently
        trusted samples.

        This is the simple and reliable v1 approach.
        """

        self.train()

    # ========================================================
    # GET PROFILE
    # ========================================================

    def get_profile(self):
        """
        Return the current Gaussian profile.
        """

        if self.mean is None or self.covariance is None:
            return None

        return {
            "mean": self.mean,
            "covariance": self.covariance,
            "sample_count": self.sample_count
        }

    # ========================================================
    # CHECK WHETHER PROFILE EXISTS
    # ========================================================

    def exists(self):
        """
        Check whether this user currently has enough data
        to have a trained Gaussian profile.
        """

        return (
            self.mean is not None
            and self.covariance is not None
        )


# ============================================================
# TEST
# ============================================================

if __name__ == "__main__":

    USER_ID = "test_user_001"

    profile = UserProfile(USER_ID)

    try:

        profile.train()

        print("\nGaussian profile created.")
        print("User:", USER_ID)
        print("Trusted samples:", profile.sample_count)

        print("\nMean vector:")
        print(profile.mean)

        print("\nCovariance matrix:")
        print(profile.covariance)

    except ValueError as e:

        print("Could not train profile:")
        print(e)
