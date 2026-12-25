
"""
ProfileService database repository.

Integrates with the existing CW2 SQL Server database.
Supports multiple stored procedure result sets.
Does not create or modify database objects.
"""

from database import engine


class ProfileRepository:

    PROCEDURES = {
        "create": "CW2.sp_CreateUserProfile",
        "get": "CW2.sp_GetUserProfile",
        "update": "CW2.sp_UpdateUserProfile",
        "delete": "CW2.sp_DeleteUserProfile"
    }

    def _execute(self, operation, parameters):
        """
        Execute an approved stored procedure and retrieve
        all returned result sets.
        """

        if operation not in self.PROCEDURES:
            raise ValueError("Unsupported database operation")

        procedure = self.PROCEDURES[operation]

        parameter_names = list(parameters.keys())

        parameter_sql = ", ".join(
            f"@{name} = ?"
            for name in parameter_names
        )

        sql = f"EXEC {procedure} {parameter_sql}"

        connection = engine.raw_connection()
        cursor = None

        try:
            cursor = connection.cursor()

            values = tuple(parameters.values())

            cursor.execute(sql, values)

            result_sets = []

            while True:

                if cursor.description:
                    columns = [
                        column[0]
                        for column in cursor.description
                    ]

                    rows = cursor.fetchall()

                    result_sets.append([
                        dict(zip(columns, row))
                        for row in rows
                    ])

                if not cursor.nextset():
                    break

            if operation in ("create", "update", "delete"):
                connection.commit()

            return result_sets

        except Exception:
            connection.rollback()
            raise

        finally:
            if cursor is not None:
                cursor.close()

            connection.close()

    def create_profile(
        self,
        authenticator_user_id,
        username,
        email,
        first_name,
        last_name,
        about_me,
        location_id,
        height,
        weight,
        birthday,
        measurement_units,
        activity_time_preference
    ):

        return self._execute(
            "create",
            {
                "AuthenticatorUserID": authenticator_user_id,
                "Username": username,
                "Email": email,
                "FirstName": first_name,
                "LastName": last_name,
                "AboutMe": about_me,
                "LocationID": location_id,
                "Height": height,
                "Weight": weight,
                "Birthday": birthday,
                "MeasurementUnits": measurement_units,
                "ActivityTimePreference": activity_time_preference
            }
        )

    def get_profile(self, user_id):

        return self._execute(
            "get",
            {
                "UserID": user_id
            }
        )

    def update_profile(
        self,
        user_id,
        about_me=None,
        update_about_me=False,
        height=None,
        update_height=False,
        weight=None,
        update_weight=False,
        activity_time_preference=None,
        update_activity_time_preference=False
    ):

        if not any([
            update_about_me,
            update_height,
            update_weight,
            update_activity_time_preference
        ]):
            raise ValueError(
                "At least one profile field must be selected."
            )

        return self._execute(
            "update",
            {
                "UserID": user_id,
                "AboutMe": about_me,
                "UpdateAboutMe": update_about_me,
                "Height": height,
                "UpdateHeight": update_height,
                "Weight": weight,
                "UpdateWeight": update_weight,
                "ActivityTimePreference": activity_time_preference,
                "UpdateActivityTimePreference":
                    update_activity_time_preference
            }
        )

    def delete_profile(self, user_id):

        return self._execute(
            "delete",
            {
                "UserID": user_id
            }
        )


    def get_profile_activities(self, user_id):

        connection = engine.raw_connection()
        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT
                    A.ActivityID,
                    A.ActivityName
                FROM CW2.USER_ACTIVITY AS UA
                INNER JOIN CW2.ACTIVITY AS A
                    ON UA.ActivityID = A.ActivityID
                WHERE UA.UserID = ?
                ORDER BY A.ActivityName
                """,
                (user_id,)
            )

            columns = [column[0] for column in cursor.description]

            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

        finally:
            if cursor is not None:
                cursor.close()

            connection.close()

    def replace_profile_activities(self, user_id, activity_ids):
        """
        Replace a user's preferred activities atomically.

        An empty activity_ids list removes all preferences.
        """

        connection = engine.raw_connection()
        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT UserID
                FROM CW2.USER_PROFILE
                WHERE UserID = ?
                """,
                (user_id,)
            )

            if cursor.fetchone() is None:
                raise LookupError("User profile not found.")

            if activity_ids:
                placeholders = ", ".join(
                    "?" for _ in activity_ids
                )

                cursor.execute(
                    f"""
                    SELECT ActivityID
                    FROM CW2.ACTIVITY
                    WHERE ActivityID IN ({placeholders})
                    """,
                    tuple(activity_ids)
                )

                existing_ids = {
                    row[0] for row in cursor.fetchall()
                }

                missing_ids = set(activity_ids) - existing_ids

                if missing_ids:
                    raise ValueError(
                        "One or more activity IDs do not exist."
                    )

            cursor.execute(
                """
                DELETE FROM CW2.USER_ACTIVITY
                WHERE UserID = ?
                """,
                (user_id,)
            )

            if activity_ids:
                cursor.executemany(
                    """
                    INSERT INTO CW2.USER_ACTIVITY
                        (UserID, ActivityID)
                    VALUES (?, ?)
                    """,
                    [
                        (user_id, activity_id)
                        for activity_id in activity_ids
                    ]
                )

            connection.commit()

            return self.get_profile_activities(user_id)

        except Exception:
            connection.rollback()
            raise

        finally:
            if cursor is not None:
                cursor.close()

            connection.close()


# Shared repository instance
profile_repository = ProfileRepository()
