from listener import Listener
from features import FeatureExtractor
from database import (
init_db,
create_user,
store_sample
)
from profile import UserProfile
from mahalanobis import MahalanobisDetector

USER_ID = "test_user_001"
PASSWORD_LENGTH = 4
ENROLLMENT_SAMPLES = 15

# ---------------------------------------

# 1. Initialize database

# ---------------------------------------

init_db()

create_user(
USER_ID,
PASSWORD_LENGTH
)

# ---------------------------------------

# 2. Collect real typing samples

# ---------------------------------------

extractor = FeatureExtractor()

print("\n========================================")
print("       SEKEYURE MAHALANOBIS TEST")
print("========================================")

print(f"\nWe need {ENROLLMENT_SAMPLES} samples.")
print("Type the SAME 4-digit PIN each time.")
print("Press Enter after typing it.")

for i in range(ENROLLMENT_SAMPLES):


    print("\n----------------------------------------")
    print(f"Sample {i + 1}/{ENROLLMENT_SAMPLES}")
    print("----------------------------------------")

    listener = Listener()

    raw_data = listener.start()

    result = extractor.extract(raw_data)
    print("Raw data:", raw_data)
    print("Extraction result:", result)

    if result["vector"] is None:

        print("Invalid sample:", result["reason"])
        print("This sample will NOT be stored.")
        continue

    vector = result["vector"]

    sample_id = store_sample(
    USER_ID,
    vector,
    trusted=True
)

    print("Sample stored.")
    print("Sample ID:", sample_id)
    print("Feature count:", len(vector))


# ---------------------------------------

# 3. Train Gaussian profile

# ---------------------------------------

print("\n========================================")
print("Training Gaussian profile...")
print("========================================")

profile = UserProfile(USER_ID)

try:


    profile.train()

    print("Gaussian profile trained successfully.")
    print("Trusted samples:", profile.sample_count)


except ValueError as e:


    print("Training failed:")
    print(e)

    raise SystemExit


# ---------------------------------------

# 4. Load Mahalanobis detector

# ---------------------------------------

detector = MahalanobisDetector(USER_ID)

detector.load_profile()

print("\nMahalanobis detector ready.")

# ---------------------------------------

# 5. Manually type a NEW sample

# ---------------------------------------

print("\n========================================")
print("          AUTHENTICATION TEST")
print("========================================")

print("\nType the SAME 4-digit PIN.")
print("Press Enter when finished.")

listener = Listener()

raw_data = listener.start()

result = extractor.extract(raw_data)

if result["vector"] is None:


    print("\nAuthentication sample invalid:")
    print(result["reason"])

    raise SystemExit

test_vector = result["vector"]

# ---------------------------------------

# 6. Calculate Mahalanobis distance

# ---------------------------------------

distance = detector.score(test_vector)

print("\n========================================")
print("             RESULT")
print("========================================")

print("Feature vector:")
print(test_vector)

print("\nMahalanobis distance:")
print(distance)

print("\n========================================")
