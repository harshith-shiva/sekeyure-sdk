import csv
import numpy as np

from listener import Listener
from features import FeatureExtractor
from mahalanobis import MahalanobisDetector
from isolationforest import IsolationForestDetector


# ============================================================
# CONFIGURATION
# ============================================================

USER_ID = "test_user_009"
PASSWORD_LENGTH = 4

GENUINE_SAMPLES = 30
IMPOSTOR_SAMPLES = 30

OUTPUT_FILE = "calibration_results.csv"


# ============================================================
# SAMPLE COLLECTION
# ============================================================

def collect_sample():

    listener = Listener()

    print("\n----------------------------------------")
    print(f"Type the {PASSWORD_LENGTH}-digit PIN.")
    print("Press Enter when finished.")
    print("----------------------------------------")

    raw_data = listener.start()

    extractor = FeatureExtractor()
    result = extractor.extract(raw_data)

    if result["vector"] is None:

        print(
            "Invalid sample:",
            result["reason"]
        )

        return None

    vector = np.asarray(
        result["vector"],
        dtype=float
    )

    return vector


# ============================================================
# COLLECT GENUINE DATA
# ============================================================

def collect_genuine():

    print("\n")
    print("========================================")
    print("       GENUINE SAMPLE COLLECTION")
    print("========================================")

    print(
        f"\nYou will type your PIN "
        f"{GENUINE_SAMPLES} times."
    )

    input(
        "\nPress Enter when you are ready..."
    )

    samples = []

    while len(samples) < GENUINE_SAMPLES:

        number = len(samples) + 1

        print("\n========================================")
        print(f"       GENUINE SAMPLE {number}/{GENUINE_SAMPLES}")
        print("========================================")

        vector = collect_sample()

        if vector is None:
            print("Sample discarded.")
            continue

        samples.append(vector)

        print("✓ Genuine sample recorded.")

    return samples


# ============================================================
# COLLECT IMPOSTOR DATA
# ============================================================

def collect_impostor():

    print("\n")
    print("========================================")
    print("       IMPOSTOR SAMPLE COLLECTION")
    print("========================================")

    print(
        f"\nThe other person will type the SAME PIN "
        f"{IMPOSTOR_SAMPLES} times."
    )

    print(
        "\nIMPORTANT:"
        "\n- Do NOT change the PIN."
        "\n- The purpose is to test typing behavior."
        "\n- These samples will NOT be added to the user's profile."
    )

    input(
        "\nPress Enter when the impostor is ready..."
    )

    samples = []

    while len(samples) < IMPOSTOR_SAMPLES:

        number = len(samples) + 1

        print("\n========================================")
        print(f"       IMPOSTOR SAMPLE {number}/{IMPOSTOR_SAMPLES}")
        print("========================================")

        vector = collect_sample()

        if vector is None:
            print("Sample discarded.")
            continue

        samples.append(vector)

        print("✓ Impostor sample recorded.")

    return samples


# ============================================================
# MODEL SCORING
# ============================================================

def score_samples(
    mahalanobis,
    isolation_forest,
    samples
):

    mahalanobis_scores = []
    isolation_forest_scores = []

    for vector in samples:

        m_score = mahalanobis.score(vector)

        if_score = isolation_forest.score(vector)

        mahalanobis_scores.append(m_score)

        isolation_forest_scores.append(if_score)

    return (
        np.array(mahalanobis_scores),
        np.array(isolation_forest_scores)
    )


# ============================================================
# MAHALANOBIS THRESHOLD EVALUATION
# ============================================================

def evaluate_mahalanobis(
    genuine_scores,
    impostor_scores
):

    all_scores = np.concatenate([
        genuine_scores,
        impostor_scores
    ])

    thresholds = np.linspace(
        np.min(all_scores),
        np.max(all_scores),
        500
    )

    results = []

    for threshold in thresholds:

        # Mahalanobis:
        # lower = normal
        # higher = anomalous

        genuine_rejected = np.sum(
            genuine_scores > threshold
        )

        impostor_accepted = np.sum(
            impostor_scores <= threshold
        )

        frr = (
            genuine_rejected /
            len(genuine_scores)
        )

        far = (
            impostor_accepted /
            len(impostor_scores)
        )

        results.append({
            "threshold": threshold,
            "far": far,
            "frr": frr
        })

    return results


# ============================================================
# ISOLATION FOREST THRESHOLD EVALUATION
# ============================================================

def evaluate_isolation_forest(
    genuine_scores,
    impostor_scores
):

    all_scores = np.concatenate([
        genuine_scores,
        impostor_scores
    ])

    thresholds = np.linspace(
        np.min(all_scores),
        np.max(all_scores),
        500
    )

    results = []

    for threshold in thresholds:

        # Isolation Forest:
        # HIGHER = more normal
        # LOWER  = more anomalous
        #
        # Therefore:
        # score >= threshold → accept
        # score < threshold  → reject

        genuine_rejected = np.sum(
            genuine_scores < threshold
        )

        impostor_accepted = np.sum(
            impostor_scores >= threshold
        )

        frr = (
            genuine_rejected /
            len(genuine_scores)
        )

        far = (
            impostor_accepted /
            len(impostor_scores)
        )

        results.append({
            "threshold": threshold,
            "far": far,
            "frr": frr
        })

    return results


# ============================================================
# FIND EER
# ============================================================

def find_eer(results):

    best_result = min(
        results,
        key=lambda x: abs(
            x["far"] - x["frr"]
        )
    )

    return best_result


# ============================================================
# FIND SECURITY-ORIENTED THRESHOLD
# ============================================================

def find_threshold_at_far(
    results,
    target_far=0.05
):

    # Find thresholds whose FAR is
    # at or below the requested target.

    valid = [
        result
        for result in results
        if result["far"] <= target_far
    ]

    if not valid:
        return None

    # Among valid thresholds, choose
    # the one with the lowest FRR.

    best = min(
        valid,
        key=lambda x: x["frr"]
    )

    return best


# ============================================================
# PRINT RESULTS
# ============================================================

def print_model_results(
    model_name,
    results
):

    eer = find_eer(results)

    print("\n")
    print("========================================")
    print(f"       {model_name} CALIBRATION")
    print("========================================")

    print("\nEER operating point:")
    print(
        f"Threshold : {eer['threshold']:.6f}"
    )
    print(
        f"FAR       : {eer['far']:.4f} "
        f"({eer['far'] * 100:.2f}%)"
    )
    print(
        f"FRR       : {eer['frr']:.4f} "
        f"({eer['frr'] * 100:.2f}%)"
    )

    print("\nSecurity-oriented thresholds:")

    for target_far in [0.10, 0.05, 0.01]:

        result = find_threshold_at_far(
            results,
            target_far
        )

        if result is None:

            print(
                f"FAR <= {target_far * 100:.0f}% : "
                "No threshold found"
            )

        else:

            print(
                f"FAR <= {target_far * 100:.0f}% : "
                f"threshold={result['threshold']:.6f}, "
                f"FAR={result['far'] * 100:.2f}%, "
                f"FRR={result['frr'] * 100:.2f}%"
            )


# ============================================================
# SAVE RAW RESULTS
# ============================================================

def save_calibration_data(
    genuine_mahalanobis,
    genuine_if,
    impostor_mahalanobis,
    impostor_if
):

    with open(
        OUTPUT_FILE,
        "w",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "sample_type",
            "sample_number",
            "mahalanobis",
            "isolation_forest"
        ])

        for i in range(
            len(genuine_mahalanobis)
        ):

            writer.writerow([
                "genuine",
                i + 1,
                genuine_mahalanobis[i],
                genuine_if[i]
            ])

        for i in range(
            len(impostor_mahalanobis)
        ):

            writer.writerow([
                "impostor",
                i + 1,
                impostor_mahalanobis[i],
                impostor_if[i]
            ])

    print(
        f"\nCalibration data saved to "
        f"{OUTPUT_FILE}"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print("\n")
    print("========================================")
    print("          SEKEYURE CALIBRATION")
    print("========================================")

    print("\nUser:", USER_ID)

    # --------------------------------------------------------
    # Load models
    # --------------------------------------------------------

    print("\nLoading models...")

    mahalanobis = MahalanobisDetector(
        USER_ID
    )

    mahalanobis.load_profile()

    isolation_forest = IsolationForestDetector(
        USER_ID
    )

    if not isolation_forest.load():

        raise ValueError(
            "No Isolation Forest model found. "
            "Train it before running calibration."
        )

    print("✓ Mahalanobis loaded")
    print("✓ Isolation Forest loaded")

    # --------------------------------------------------------
    # Genuine samples
    # --------------------------------------------------------

    genuine_samples = collect_genuine()

    # --------------------------------------------------------
    # Impostor samples
    # --------------------------------------------------------

    impostor_samples = collect_impostor()

    # --------------------------------------------------------
    # Score genuine samples
    # --------------------------------------------------------

    print("\n")
    print("========================================")
    print("       SCORING GENUINE SAMPLES")
    print("========================================")

    (
        genuine_mahalanobis,
        genuine_if
    ) = score_samples(
        mahalanobis,
        isolation_forest,
        genuine_samples
    )

    # --------------------------------------------------------
    # Score impostor samples
    # --------------------------------------------------------

    print("\n")
    print("========================================")
    print("       SCORING IMPOSTOR SAMPLES")
    print("========================================")

    (
        impostor_mahalanobis,
        impostor_if
    ) = score_samples(
        mahalanobis,
        isolation_forest,
        impostor_samples
    )

    # --------------------------------------------------------
    # Print distributions
    # --------------------------------------------------------

    print("\n")
    print("========================================")
    print("           SCORE SUMMARY")
    print("========================================")

    print("\nMahalanobis:")
    print(
        f"Genuine  mean={np.mean(genuine_mahalanobis):.4f} "
        f"std={np.std(genuine_mahalanobis):.4f}"
    )
    print(
        f"Impostor mean={np.mean(impostor_mahalanobis):.4f} "
        f"std={np.std(impostor_mahalanobis):.4f}"
    )

    print("\nIsolation Forest:")
    print(
        f"Genuine  mean={np.mean(genuine_if):.4f} "
        f"std={np.std(genuine_if):.4f}"
    )
    print(
        f"Impostor mean={np.mean(impostor_if):.4f} "
        f"std={np.std(impostor_if):.4f}"
    )

    # --------------------------------------------------------
    # Evaluate Mahalanobis
    # --------------------------------------------------------

    mahalanobis_results = evaluate_mahalanobis(
        genuine_mahalanobis,
        impostor_mahalanobis
    )

    print_model_results(
        "MAHALANOBIS",
        mahalanobis_results
    )

    # --------------------------------------------------------
    # Evaluate Isolation Forest
    # --------------------------------------------------------

    if_results = evaluate_isolation_forest(
        genuine_if,
        impostor_if
    )

    print_model_results(
        "ISOLATION FOREST",
        if_results
    )

    # --------------------------------------------------------
    # Save raw data
    # --------------------------------------------------------

    save_calibration_data(
        genuine_mahalanobis,
        genuine_if,
        impostor_mahalanobis,
        impostor_if
    )

    # --------------------------------------------------------
    # Final
    # --------------------------------------------------------

    print("\n")
    print("========================================")
    print("       CALIBRATION COMPLETE")
    print("========================================")

    print(
        "\nThe thresholds above are empirical "
        "results from this calibration dataset."
    )

    print(
        "\nDo NOT hardcode the EER threshold yet."
    )

    print(
        "Use the FAR/FRR tradeoff to choose the "
        "operating point for your application."
    )


if __name__ == "__main__":
    main()