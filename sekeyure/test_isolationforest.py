from listener import Listener
from features import FeatureExtractor
from isolationforest import IsolationForestDetector


USER_ID = "test_user_001"


extractor = FeatureExtractor()

detector = IsolationForestDetector(USER_ID)


print("\n========================================")
print("       ISOLATION FOREST TEST")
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


score = detector.score(test_vector)

prediction = detector.predict(test_vector)


print("\n========================================")
print("             RESULT")
print("========================================")

print("Feature vector:")
print(test_vector)

print("\nIsolation Forest score:")
print(score)

print("\nIsolation Forest prediction:")
print(prediction)

print("\n========================================")