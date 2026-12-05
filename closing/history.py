import json


def read_record(connection, record_id):
    row = connection.execute(
        'SELECT record_json FROM closing_records WHERE record_id = ?', (record_id,),
    ).fetchone()
    return json.loads(row['record_json']) if row is not None else None


def get_round_record(connection, round_id):
    row = connection.execute(
        'SELECT record_json FROM closing_records WHERE round_id = ?', (round_id,),
    ).fetchone()
    return json.loads(row['record_json']) if row is not None else None
