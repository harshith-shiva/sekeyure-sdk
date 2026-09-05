from profile import UserProfile

USER_ID = "test_user_001"

profile = UserProfile(USER_ID)

try:
    profile.train()

    print("Gaussian profile trained!")
    print("Trusted samples:", profile.sample_count)

    print("\nMean:")
    print(profile.mean)

    print("\nCovariance:")
    print(profile.covariance)

except ValueError as e:
    print("Training failed:")
    print(e)