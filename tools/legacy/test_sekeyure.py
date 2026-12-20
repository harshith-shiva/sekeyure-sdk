from listener import Listener
from features import FeatureExtractor

from database import (
    init_db,
    create_user,
    user_exists,
    store_sample,
    get_trusted_sample_count
)

from profile import UserProfile
from mahalanobis import MahalanobisDetector
from isolationforest import IsolationForestDetector


# ============================================================
# CONFIGURATION
# ============================================================

USER_ID = "test_user_002"
PASSWORD_LENGTH = 4

ENROLLMENT_THRESHOLD = 8
ISOLATION_FOREST_THRESHOLD = 30


extractor = FeatureExtractor()


# ============================================================
# COLLECT ONE SAMPLE
# ============================================================

def collect_sample():

    print("\n----------------------------------------")
    print("Type the SAME 4-digit PIN.")
    print("Press Enter when finished.")
    print("----------------------------------------")

    listener = Listener()

    raw_data = listener.start()
    print("\nDEBUG:")
    print("final_length:", raw_data["final_length"])
    print("event_count:", len(raw_data["events"]))
    print("events:", raw_data["events"])

    result = extractor.extract(raw_data)

    if result["vector"] is None:

        print("\nInvalid sample:")
        print(result["reason"])

        return None

    return result["vector"]


# ============================================================
# ENROLLMENT
# ============================================================

def enrollment_phase(trusted_count):

    print("\n========================================")
    print("          ENROLLMENT PHASE")
    print("========================================")

    print(
        f"Existing trusted samples: "
        f"{trusted_count}"
    )

    while trusted_count < ENROLLMENT_THRESHOLD:

        sample_number = trusted_count + 1

        print(
            f"\nEnrollment sample "
            f"{sample_number}/{ENROLLMENT_THRESHOLD}"
        )

        vector = collect_sample()

        if vector is None:
            continue

        store_sample(
            USER_ID,
            vector,
            trusted=True
        )

        trusted_count = get_trusted_sample_count(
            USER_ID
        )

        print("\nSample accepted.")

        print(
            f"Trusted samples: "
            f"{trusted_count}/{ENROLLMENT_THRESHOLD}"
        )

    # --------------------------------------------------------
    # We have now reached 8 samples.
    # Build Gaussian profile immediately.
    # --------------------------------------------------------

    print("\n========================================")
    print("       ENROLLMENT COMPLETE")
    print("========================================")

    print("Building Gaussian profile...")

    profile = UserProfile(USER_ID)

    profile.train()

    print("Gaussian profile created.")

    return trusted_count


# ============================================================
# MAHALANOBIS PHASE
# ============================================================

def mahalanobis_phase(trusted_count):

    print("\n========================================")
    print("        MAHALANOBIS PHASE")
    print("========================================")

    print(
        f"Trusted samples: "
        f"{trusted_count}/{ISOLATION_FOREST_THRESHOLD}"
    )

    detector = MahalanobisDetector(USER_ID)

    while trusted_count < ISOLATION_FOREST_THRESHOLD:

        sample_number = trusted_count + 1

        print("\n----------------------------------------")

        print(
            f"Authentication sample #{sample_number}"
        )

        print(
            f"Progress: "
            f"{trusted_count}/{ISOLATION_FOREST_THRESHOLD}"
        )

        print("----------------------------------------")

        vector = collect_sample()

        if vector is None:
            continue

        distance = detector.score(vector)

        print("\nMahalanobis distance:")
        print(distance)

        # ----------------------------------------------------
        # TEMPORARY FOR V1 TESTING
        #
        # We are treating the sample as trusted so that we
        # can test the lifecycle.
        #
        # Later the Risk Engine decides this.
        # ----------------------------------------------------

        print("\n[TEST MODE]")
        print("Sample considered trusted.")

        store_sample(
            USER_ID,
            vector,
            trusted=True
        )

        trusted_count = get_trusted_sample_count(
            USER_ID
        )

        print(
            "\nTrusted samples:",
            trusted_count
        )

        # ----------------------------------------------------
        # Update Gaussian profile with the newly trusted
        # sample.
        # ----------------------------------------------------

        profile = UserProfile(USER_ID)

        profile.update()

        print("Gaussian profile updated.")

    return trusted_count


# ============================================================
# TRAIN ISOLATION FOREST
# ============================================================

def train_isolation_forest():

    print("\n========================================")
    print("      TRAINING ISOLATION FOREST")
    print("========================================")

    detector = IsolationForestDetector(USER_ID)

    detector.train()

    print("\nIsolation Forest ready.")

    return detector


# ============================================================
# FULL MODEL PHASE
# ============================================================

def full_authentication_phase():

    print("\n========================================")
    print("       FULL AUTHENTICATION PHASE")
    print("========================================")

    print("Models active:")
    print("  ✓ Mahalanobis")
    print("  ✓ Isolation Forest")

    while True:

        print("\n========================================")
        print("       NEW AUTHENTICATION")
        print("========================================")

        vector = collect_sample()

        if vector is None:
            continue

        # ----------------------------------------------------
        # Mahalanobis
        # ----------------------------------------------------

        mahalanobis = MahalanobisDetector(
            USER_ID
        )

        mahalanobis_distance = mahalanobis.score(
            vector
        )

        # ----------------------------------------------------
        # Isolation Forest
        # ----------------------------------------------------

        isolation_forest = IsolationForestDetector(
            USER_ID
        )

        isolation_score = isolation_forest.score(
            vector
        )

        isolation_prediction = (
            isolation_forest.predict(vector)
        )

        # ----------------------------------------------------
        # DISPLAY RESULTS
        # ----------------------------------------------------

        print("\n----------------------------------------")
        print("MODEL RESULTS")
        print("----------------------------------------")

        print(
            "Mahalanobis distance:",
            mahalanobis_distance
        )

        print(
            "Isolation Forest score:",
            isolation_score
        )

        print(
            "Isolation Forest prediction:",
            isolation_prediction
        )

        print("----------------------------------------")

        # ----------------------------------------------------
        # NO DECISION YET
        #
        # Risk Engine will eventually go here.
        # ----------------------------------------------------

        print("\n[TEST MODE]")
        print("Risk Engine not implemented yet.")


# ============================================================
# MAIN STATE-AWARE CONTROLLER
# ============================================================

def main():

    init_db()

    print("\n========================================")
    print("          SEKEYURE LIFECYCLE")
    print("========================================")

    print("\nUser ID:", USER_ID)

    # ========================================================
    # STEP 1 — CHECK USER
    # ========================================================

    if not user_exists(USER_ID):

        print("\nUser does not exist.")

        print("Creating new user...")

        create_user(
            USER_ID,
            PASSWORD_LENGTH
        )

        print("User created successfully.")

    else:

        print("\nExisting user found.")

    # ========================================================
    # STEP 2 — CHECK CURRENT STATE
    # ========================================================

    trusted_count = get_trusted_sample_count(
        USER_ID
    )

    print(
        "\nCurrent trusted samples:",
        trusted_count
    )

    # ========================================================
    # STATE A — LESS THAN 8
    # ========================================================

    if trusted_count < ENROLLMENT_THRESHOLD:

        trusted_count = enrollment_phase(
            trusted_count
        )

    # ========================================================
    # STATE B — 8 TO 29
    # ========================================================

    if (
        trusted_count >= ENROLLMENT_THRESHOLD
        and
        trusted_count < ISOLATION_FOREST_THRESHOLD
    ):

        trusted_count = mahalanobis_phase(
            trusted_count
        )

    # ========================================================
    # STATE C — 30+
    # ========================================================

    if trusted_count >= ISOLATION_FOREST_THRESHOLD:

        print("\n========================================")
        print("       30 TRUSTED SAMPLES REACHED")
        print("========================================")

        print(
            "Training Isolation Forest..."
        )

        train_isolation_forest()

        full_authentication_phase()


# ============================================================
# PROGRAM ENTRY
# ============================================================

if __name__ == "__main__":
    main()