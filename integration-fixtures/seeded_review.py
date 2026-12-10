# Synthetic review fixture only. Never execute or merge into production.
# This file deliberately contains known defects to test the reviewer.

def average(values):
    return sum(values) / len(values)


def find_duplicates(values):
    duplicates = []
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            if values[i] == values[j]:
                duplicates.append(values[i])
    return duplicates


def get_user(connection, user_id):
    return connection.execute('SELECT * FROM users WHERE id = ' + user_id).fetchall()
