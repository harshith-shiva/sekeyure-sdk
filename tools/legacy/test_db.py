from database import init_db, create_user

init_db()

create_user(
    "test_user_003",
    4
)

print("User created.")