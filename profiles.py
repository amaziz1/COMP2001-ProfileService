"""
Country Trust Trail - ProfileService API routes.
"""

from connexion.exceptions import OAuthProblem

from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID
import re

from flask import Blueprint, jsonify, request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database import engine
from profile_repository import profile_repository
from authenticator import authenticate_user, AuthenticatorError
from auth_tokens import create_access_token, verify_access_token
from functools import wraps


profiles_bp = Blueprint("profiles", __name__)

# -------------------------------------------------
# JWT AUTHENTICATION HELPER
# -------------------------------------------------


def token_required(function):
    """Require a valid JWT Bearer token."""

    @wraps(function)
    def decorated(*args, **kwargs):

        authorization = request.headers.get("Authorization", "")

        if not authorization.startswith("Bearer "):
            return error_response(
                "Authentication token is required.",
                401
            )

        token = authorization.split(" ", 1)[1].strip()

        if not token:
            return error_response(
                "Authentication token is required.",
                401
            )

        try:
            user_id = verify_access_token(token)

        except Exception:
            return error_response(
                "Invalid or expired authentication token.",
                401
            )

        # Normalise the authenticated user's UUID.
        authenticated_user_id = validate_user_id(user_id)

        if not authenticated_user_id:
            return error_response(
                "Invalid authentication token.",
                401
            )

        request.authenticated_user_id = authenticated_user_id

        # Ensure users can only access their own profiles.
        requested_user_id = kwargs.get("user_id")

        if requested_user_id is not None:

            requested_user_id = validate_user_id(requested_user_id)

            if requested_user_id != authenticated_user_id:
                return error_response(
                    "You are not authorised to access this profile.",
                    403
                )

        return function(*args, **kwargs)

    return decorated


def connexion_bearer_info(token):

    try:
        user_id = verify_access_token(token)

        valid_user_id = validate_user_id(user_id)

        if not valid_user_id:
            raise ValueError("Invalid user ID")

        return {
            "active": True,
            "sub": valid_user_id
        }

    except Exception:
        raise OAuthProblem(
            description="Invalid or expired JWT."
        )


# -------------------------------------------------
# GENERAL HELPERS
# -------------------------------------------------

def json_safe(value):

    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}

    if isinstance(value, list):
        return [json_safe(item) for item in value]

    if isinstance(value, (UUID, date)):
        return str(value)

    if isinstance(value, Decimal):
        return float(value)

    return value


def error_response(message, status):
    return jsonify({"error": message}), status


def get_json_body():

    if not request.is_json:
        return None

    return request.get_json(silent=True)


def validate_user_id(user_id):

    try:
        return str(UUID(user_id))
    except (ValueError, TypeError, AttributeError):
        return None


def database_error_response(error):

    message = str(error)

    if "50001" in message:
        return error_response("Invalid location ID.", 400)

    if any(code in message for code in ["50002", "50003", "50004"]):
        return error_response("User profile not found.", 404)

    return error_response("A database error occurred.", 500)


# -------------------------------------------------
# PROFILE INPUT VALIDATION
# -------------------------------------------------

def validate_profile_data(data, creating=False):

    if not isinstance(data, dict):
        return "A JSON object is required."

    required_fields = [
        "authenticator_user_id",
        "username",
        "email",
        "first_name",
        "last_name",
        "location_id",
        "measurement_units"
    ]

    if creating:

        for field in required_fields:

            if field not in data or data[field] is None:
                return f"Missing required field: {field}"

    string_limits = {
        "authenticator_user_id": 100,
        "username": 50,
        "email": 254,
        "first_name": 50,
        "last_name": 50,
        "about_me": 500,
        "measurement_units": 10,
        "activity_time_preference": 30
    }

    for field, limit in string_limits.items():

        value = data.get(field)

        if value is not None:

            if not isinstance(value, str):
                return f"{field} must be a string."

            if len(value) > limit:
                return f"{field} exceeds the maximum length of {limit}."

    if creating:

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            data["email"]
        ):
            return "A valid email address is required."

        if (
            not isinstance(data["location_id"], int)
            or isinstance(data["location_id"], bool)
        ):
            return "location_id must be an integer."

    if not creating and "location_id" in data:
        return (
            "Location changes are not supported by "
            "the current update procedure."
        )

    if not creating and any(
        field in data
        for field in [
            "authenticator_user_id",
            "username",
            "email",
            "first_name",
            "last_name",
            "birthday",
            "measurement_units"
        ]
    ):
        return "One or more requested fields cannot be updated."

    if "birthday" in data and data["birthday"] is not None:

        try:
            date.fromisoformat(data["birthday"])
        except (ValueError, TypeError):
            return "birthday must use YYYY-MM-DD format."

    for field in ["height", "weight"]:

        value = data.get(field)

        if value is not None:

            if isinstance(value, bool):
                return f"{field} must be a number."

            try:
                number = Decimal(str(value))
            except (InvalidOperation, ValueError):
                return f"{field} must be a valid number."

            if not number.is_finite():
                return f"{field} must be finite."

            if abs(number) > Decimal("999.99"):
                return f"{field} exceeds the database decimal limit."

    return None


# -------------------------------------------------
# AUTHENTICATE USER
# -------------------------------------------------

@profiles_bp.route("/auth/login", methods=["POST"])
def login():

    data = get_json_body()

    if not isinstance(data, dict):
        return error_response("A JSON object is required.", 400)

    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not email.strip():
        return error_response("A valid email is required.", 400)

    if not isinstance(password, str) or not password:
        return error_response("A password is required.", 400)

    try:

        verified = authenticate_user(email, password)

        if not verified:
            return error_response("Invalid login credentials.", 401)

        with engine.connect() as connection:

            result = connection.execute(
                text("""
                    SELECT
                        UserID,
                        AuthenticatorUserID,
                        Username,
                        Email
                    FROM CW2.USER_PROFILE
                    WHERE Email = :email
                """),
                {"email": email.strip()}
            )

            profile = result.mappings().first()

        if profile is None:
            return error_response(
                "No ProfileService account exists for this email.",
                404
            )

        access_token = create_access_token(profile["UserID"])

        return jsonify({
            "message": "Authentication successful.",
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": 1800,
            "user_id": str(profile["UserID"]),
            "authenticator_user_id": profile["AuthenticatorUserID"],
            "username": profile["Username"],
            "email": profile["Email"]
        }), 200

    except AuthenticatorError:
        return error_response(
            "University authentication service unavailable.",
            503
        )

    except SQLAlchemyError:
        return error_response(
            "Unable to retrieve the user profile.",
            500
        )

    except RuntimeError:
        return error_response(
            "Authentication token configuration error.",
            500
        )


# -------------------------------------------------
# CREATE PROFILE
# -------------------------------------------------

@profiles_bp.route("/profiles", methods=["POST"])
def create_profile(data=None):

    if data is None:
        data = get_json_body()

    error = validate_profile_data(data, creating=True)

    if error:
        return error_response(error, 400)

    try:

        result = profile_repository.create_profile(
            authenticator_user_id=data["authenticator_user_id"],
            username=data["username"],
            email=data["email"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            about_me=data.get("about_me"),
            location_id=data["location_id"],
            height=data.get("height"),
            weight=data.get("weight"),
            birthday=data.get("birthday"),
            measurement_units=data["measurement_units"],
            activity_time_preference=data.get(
                "activity_time_preference"
            )
        )

        user_id = result[0][0]["UserID"]

        return jsonify({
            "message": "Profile created successfully.",
            "user_id": str(user_id)
        }), 201

    except SQLAlchemyError as error:
        return database_error_response(error)

    except Exception:
        return error_response("Unable to create profile.", 500)


# -------------------------------------------------
# GET PROFILE
# -------------------------------------------------

@profiles_bp.route("/profiles/<user_id>", methods=["GET"])
@token_required
def get_profile(user_id):

    valid_id = validate_user_id(user_id)

    if not valid_id:
        return error_response("Invalid user ID.", 400)

    try:

        result = profile_repository.get_profile(valid_id)

        if not result or not result[0]:
            return error_response("Profile not found.", 404)

        profile = result[0][0]

        activities = result[1] if len(result) > 1 else []

        return jsonify({
            "profile": json_safe(profile),
            "preferred_activities": json_safe(activities)
        }), 200

    except SQLAlchemyError as error:
        return database_error_response(error)

    except Exception:
        return error_response("Unable to retrieve profile.", 500)


# -------------------------------------------------
# UPDATE PROFILE
# -------------------------------------------------

@profiles_bp.route("/profiles/<user_id>", methods=["PUT"])
@token_required
def update_profile(user_id, data=None):

    valid_id = validate_user_id(user_id)

    if not valid_id:
        return error_response("Invalid user ID.", 400)

    if data is None:
        data = get_json_body()

    error = validate_profile_data(data)

    if error:
        return error_response(error, 400)

    allowed_fields = {
        "about_me",
        "height",
        "weight",
        "activity_time_preference"
    }

    if not allowed_fields.intersection(data):
        return error_response(
            "No supported profile fields were supplied.",
            400
        )

    try:

        result = profile_repository.update_profile(
            user_id=valid_id,

            about_me=data.get("about_me"),
            update_about_me="about_me" in data,

            height=data.get("height"),
            update_height="height" in data,

            weight=data.get("weight"),
            update_weight="weight" in data,

            activity_time_preference=data.get(
                "activity_time_preference"
            ),
            update_activity_time_preference=
                "activity_time_preference" in data
        )

        updated_profile = (
            result[0][0] if result and result[0] else {}
        )

        return jsonify({
            "message": "Profile updated successfully.",
            "profile": json_safe(updated_profile)
        }), 200

    except SQLAlchemyError as error:
        return database_error_response(error)

    except ValueError as error:
        return error_response(str(error), 400)

    except Exception:
        return error_response("Unable to update profile.", 500)


# -------------------------------------------------
# DELETE PROFILE
# -------------------------------------------------

@profiles_bp.route("/profiles/<user_id>", methods=["DELETE"])
@token_required
def delete_profile(user_id):

    valid_id = validate_user_id(user_id)

    if not valid_id:
        return error_response("Invalid user ID.", 400)

    try:

        result = profile_repository.delete_profile(valid_id)

        confirmation = (
            result[0][0] if result and result[0] else {}
        )

        return jsonify(json_safe(confirmation)), 200

    except SQLAlchemyError as error:
        return database_error_response(error)

    except Exception:
        return error_response("Unable to delete profile.", 500)


# -------------------------------------------------
# GET LOCATIONS
# -------------------------------------------------

@profiles_bp.route("/locations", methods=["GET"])
def get_locations():

    try:

        with engine.connect() as connection:

            result = connection.execute(text("""
                SELECT
                    LocationID,
                    LocationName,
                    County,
                    Country
                FROM CW2.LOCATION_LOOKUP
                ORDER BY Country, County, LocationName
            """))

            locations = [
                dict(row)
                for row in result.mappings().all()
            ]

        return jsonify(json_safe(locations)), 200

    except SQLAlchemyError:
        return error_response("Unable to retrieve locations.", 500)


# -------------------------------------------------
# GET AVAILABLE ACTIVITIES
# -------------------------------------------------

@profiles_bp.route("/activities", methods=["GET"])
def get_activities():

    try:

        with engine.connect() as connection:

            result = connection.execute(text("""
                SELECT
                    ActivityID,
                    ActivityName
                FROM CW2.ACTIVITY
                ORDER BY ActivityName
            """))

            activities = [
                dict(row)
                for row in result.mappings().all()
            ]

        return jsonify(json_safe(activities)), 200

    except SQLAlchemyError:
        return error_response("Unable to retrieve activities.", 500)


# -------------------------------------------------
# GET AND REPLACE PREFERRED ACTIVITIES
# -------------------------------------------------

@profiles_bp.route(
    "/profiles/<user_id>/activities",
    methods=["GET", "PUT"]
)
@token_required
def manage_profile_activities(user_id, data=None):

    valid_id = validate_user_id(user_id)

    if not valid_id:
        return error_response("Invalid user ID.", 400)

    try:

        if request.method == "GET":

            activities = (
                profile_repository.get_profile_activities(valid_id)
            )

            return jsonify(json_safe(activities)), 200

        if data is None:
            data = get_json_body()

        if not isinstance(data, dict):
            return error_response("A JSON object is required.", 400)

        activity_ids = data.get("activity_ids")

        if not isinstance(activity_ids, list):
            return error_response(
                "activity_ids must be a list.",
                400
            )

        if any(
            not isinstance(activity_id, int)
            or isinstance(activity_id, bool)
            for activity_id in activity_ids
        ):
            return error_response(
                "Every activity ID must be an integer.",
                400
            )

        if len(activity_ids) != len(set(activity_ids)):
            return error_response(
                "Duplicate activity IDs are not allowed.",
                400
            )

        activities = profile_repository.replace_profile_activities(
            valid_id,
            activity_ids
        )

        return jsonify({
            "message": "Preferred activities updated successfully.",
            "preferred_activities": json_safe(activities)
        }), 200

    except LookupError:
        return error_response("User profile not found.", 404)

    except ValueError as error:
        return error_response(str(error), 400)

    except SQLAlchemyError:
        return error_response(
            "A database error occurred while managing activities.",
            500
        )

    except Exception:
        return error_response(
            "Unable to manage preferred activities.",
            500
        )


# -------------------------------------------------
# CONNEXION API WRAPPERS
# -------------------------------------------------

@token_required
def get_profile_activities_api(user_id):
    return manage_profile_activities(user_id)


@token_required
def replace_profile_activities_api(user_id, data=None):
    return manage_profile_activities(user_id, data)
