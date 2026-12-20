import numpy as np

from listener import Listener
from features import FeatureExtractor
from mahalanobis import MahalanobisDetector
from isolationforest import IsolationForestDetector
from risk_engine import RiskEngine


USER_ID = "test_user_009"
PASSWORD_LENGTH = 4


def collect_sample():
    print("\n----------------------------------------")
    print(f"Type the {PASSWORD_LENGTH}-digit PIN.")
    print("Press Enter when finished.")
    print("----------------------------------------")

    listener = Listener()
    raw_data = listener.start()

    print("\nRaw data received.")
    print("Final length:", raw_data["final_length"])
    print("Events:", len(raw_data["events"]))

    extractor = FeatureExtractor()
    result = extractor.extract(raw_data)

    if result["vector"] is None:
        print(
            "\n✗ Feature extraction failed:",
            result["reason"]
        )
        return None

    vector = np.asarray(
        result["vector"],
        dtype=float
    )

    print("\nFeature extraction successful.")
    print("Feature vector length:", len(vector))
    print("Feature vector:")
    print(vector)

    return vector


def main():

    print("\n========================================")
    print("        SEKEYURE FULL PIPELINE TEST")
    print("========================================")

    print("\nUser:", USER_ID)

    # ------------------------------------
    # LOAD MODELS
    # ------------------------------------

    print("\nLoading models...")

    mahalanobis = MahalanobisDetector(
        USER_ID
    )

    mahalanobis.load_profile()

    print("✓ Mahalanobis profile loaded")

    isolation_forest = IsolationForestDetector(
        USER_ID
    )

    if not isolation_forest.load():
        raise ValueError(
            "Isolation Forest model not found."
        )

    print("✓ Isolation Forest loaded")

    risk_engine = RiskEngine()

    print("✓ Risk Engine loaded")

    # ------------------------------------
    # COLLECT SAMPLE
    # ------------------------------------

    vector = collect_sample()

    if vector is None:
        return

    # ------------------------------------
    # MAHALANOBIS
    # ------------------------------------

    print("\n========================================")
    print("          MAHALANOBIS")
    print("========================================")

    mahalanobis_score = (
        mahalanobis.score(vector)
    )

    print(
        f"Mahalanobis distance: "
        f"{mahalanobis_score:.6f}"
    )

    # ------------------------------------
    # ISOLATION FOREST
    # ------------------------------------

    print("\n========================================")
    print("       ISOLATION FOREST")
    print("========================================")

    isolation_forest_score = (
        isolation_forest.score(vector)
    )

    prediction = (
        isolation_forest.predict(vector)
    )

    print(
        f"IF decision score: "
        f"{isolation_forest_score:.6f}"
    )

    print(
        "IF prediction:",
        "NORMAL (+1)"
        if prediction == 1
        else "ANOMALY (-1)"
    )

    # ------------------------------------
    # RISK ENGINE
    # ------------------------------------

    print("\n========================================")
    print("          RISK ENGINE")
    print("========================================")

    risk = risk_engine.calculate_risk(
        mahalanobis_score,
        isolation_forest_score
    )

    print(
        f"Mahalanobis risk : "
        f"{risk['mahalanobis_risk']:.4f}"
    )

    print(
        f"IF risk         : "
        f"{risk['isolation_forest_risk']:.4f}"
    )

    print(
        f"Ensemble risk   : "
        f"{risk['risk_score']:.4f}"
    )

    print(
        f"Risk level      : "
        f"{risk['risk_level'].upper()}"
    )

    # ------------------------------------
    # HOST APPLICATION POLICY
    # ------------------------------------

    print("\n========================================")
    print("      HOST APPLICATION DECISION")
    print("========================================")

    risk_score = risk["risk_score"]

    if risk_score < 0.35:

        decision = "ACCEPT"

    elif risk_score < 0.70:

        decision = "REVIEW / STEP-UP"

    else:

        decision = "REJECT"

    print(
        f"Risk score : {risk_score:.4f}"
    )

    print(
        f"Decision   : {decision}"
    )

    print("\n========================================")
    print("          PIPELINE COMPLETE")
    print("========================================")


if __name__ == "__main__":
    main()