from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional
import pymysql
from datetime import date

app = FastAPI(
    title="Government Dataset Client App",
    description="API for managing government datasets and users",
    version="1.0.0"
)

# ─────────────────────────────────────────────
#  CONNECTION
# ─────────────────────────────────────────────
def get_connection():
    return pymysql.connect(
        host="mysql-ce3464a-aucegypt-0dfd.j.aivencloud.com",
        port=23380,
        user="avnadmin",
        password="AVNS_zXAhAL8BdFT2iQh5i7p",
        database="defaultdb",
        ssl_disabled=False
    )


# ─────────────────────────────────────────────
#  MODELS (Input Validation)
# ─────────────────────────────────────────────
class UserRegister(BaseModel):
    username: str
    email: str
    gender: str
    birthdate: date
    country: str
    age: int

    @field_validator("gender")
    def validate_gender(cls, v):
        if v not in ["Male", "Female", "Other"]:
            raise ValueError("Gender must be Male, Female, or Other")
        return v

    @field_validator("age")
    def validate_age(cls, v):
        if v < 0 or v > 120:
            raise ValueError("Age must be between 0 and 120")
        return v

    @field_validator("username")
    def validate_username(cls, v):
        if len(v) < 3:
            raise ValueError("Username must be at least 3 characters")
        return v


class UserUsage(BaseModel):
    email: str
    identifier: str

    @field_validator("email")
    def validate_email(cls, v):
        if "@" not in v:
            raise ValueError("Invalid email address")
        return v

    @field_validator("identifier")
    def validate_identifier(cls, v):
        if len(v) < 1:
            raise ValueError("Dataset ID cannot be empty")
        return v


# ─────────────────────────────────────────────
#  ROOT
# ─────────────────────────────────────────────
@app.get("/", tags=["Home"])
def root():
    return {"message": "Welcome to the Government Dataset API! Go to /docs to use the Swagger UI."}


# ─────────────────────────────────────────────
#  1. REGISTER A USER
# ─────────────────────────────────────────────
@app.post("/users/register", tags=["Users"])
def register_user(user: UserRegister):
    """Register a new user in the system."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            # Check if username already exists
            cursor.execute("SELECT USERNAME FROM user WHERE USERNAME = %s", (user.username,))
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="Username already exists. Please choose a different one.")

            # Check if email already exists
            cursor.execute("SELECT EMAIL FROM user WHERE EMAIL = %s", (user.email,))
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="Email already registered. Please use a different email.")

            cursor.execute(
                "INSERT INTO user (USERNAME, EMAIL, GENDER, BIRTHDATE, COUNTRY, AGE) VALUES (%s, %s, %s, %s, %s, %s)",
                (user.username, user.email, user.gender, user.birthdate, user.country, user.age)
            )
        conn.commit()
        return {"message": f"User '{user.username}' registered successfully!"}
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  2. ADD USER USAGE FOR A DATASET
# ─────────────────────────────────────────────
@app.post("/users/usage", tags=["Users"])
def add_user_usage(usage: UserUsage):
    """Add a new dataset usage record for a user."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            # Check if user exists
            cursor.execute("SELECT EMAIL FROM user WHERE EMAIL = %s", (usage.email,))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="User email not found. Please register first.")

            # Check if dataset exists
            cursor.execute("SELECT IDENTIFIER FROM datasets WHERE IDENTIFIER = %s", (usage.identifier,))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Dataset ID not found. Please enter a valid dataset ID.")

            # Check if usage already exists
            cursor.execute(
                "SELECT * FROM user_dataset WHERE EMAIL = %s AND IDENTIFIER = %s",
                (usage.email, usage.identifier)
            )
            if cursor.fetchone():
                raise HTTPException(status_code=400, detail="This user is already using this dataset.")

            cursor.execute(
                "INSERT INTO user_dataset (EMAIL, IDENTIFIER) VALUES (%s, %s)",
                (usage.email, usage.identifier)
            )
        conn.commit()
        return {"message": "Usage record added successfully!"}
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  3. VIEW USAGE FOR A USER
# ─────────────────────────────────────────────
@app.get("/users/{email}/usage", tags=["Users"])
def view_user_usage(email: str):
    """View all datasets being used by a specific user."""
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email format.")

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT ud.IDENTIFIER, d.DATA_NAME, d.CATEGORY, d.TOPIC
                FROM user_dataset ud
                JOIN datasets d ON ud.IDENTIFIER = d.IDENTIFIER
                WHERE ud.EMAIL = %s
            """, (email,))
            rows = cursor.fetchall()

        if not rows:
            raise HTTPException(status_code=404, detail="No usage records found for this user.")

        return [
            {"identifier": r[0], "data_name": r[1], "category": r[2], "topic": r[3]}
            for r in rows
        ]
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  4. VIEW DATASETS BY ORGANIZATION TYPE
# ─────────────────────────────────────────────
@app.get("/datasets/by-org-type/{org_type}", tags=["Datasets"])
def datasets_by_org_type(org_type: str):
    """View datasets filtered by organization type (e.g. federal, state, city)."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT d.IDENTIFIER, d.DATA_NAME, d.TOPIC, o.Organisation_name, o.Org_type
                FROM datasets d
                JOIN organization o ON d.Organisation_name = o.Organisation_name
                WHERE o.Org_type = %s
            """, (org_type,))
            rows = cursor.fetchall()

        if not rows:
            raise HTTPException(status_code=404, detail=f"No datasets found for organization type: {org_type}")

        return [
            {"identifier": r[0], "data_name": r[1], "topic": r[2], "organisation": r[3], "org_type": r[4]}
            for r in rows
        ]
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  5. TOP 5 CONTRIBUTING ORGANIZATIONS
# ─────────────────────────────────────────────
@app.get("/organizations/top5", tags=["Organizations"])
def top_5_organizations():
    """View the top 5 organizations contributing the most datasets."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT Organisation_name, COUNT(*) AS dataset_count
                FROM datasets
                GROUP BY Organisation_name
                ORDER BY dataset_count DESC
                LIMIT 5
            """)
            rows = cursor.fetchall()

        return [
            {"rank": i+1, "organisation": r[0], "dataset_count": r[1]}
            for i, r in enumerate(rows)
        ]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  6. VIEW DATASETS BY FORMAT
# ─────────────────────────────────────────────
@app.get("/datasets/by-format/{format_type}", tags=["Datasets"])
def datasets_by_format(format_type: str):
    """View datasets available in a specific format (e.g. CSV, JSON, XML)."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT d.IDENTIFIER, d.DATA_NAME, df.TYPEFORMAT, df.URLFORMAT
                FROM datasets d
                JOIN dataset_format df ON d.IDENTIFIER = df.IDENTIFIER
                WHERE df.TYPEFORMAT = %s
            """, (format_type,))
            rows = cursor.fetchall()

        if not rows:
            raise HTTPException(status_code=404, detail=f"No datasets found for format: {format_type}")

        return [
            {"identifier": r[0], "data_name": r[1], "format": r[2], "url": r[3]}
            for r in rows
        ]
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  7. VIEW DATASETS BY TAG
# ─────────────────────────────────────────────
@app.get("/datasets/by-tag/{tag}", tags=["Datasets"])
def datasets_by_tag(tag: str):
    """View datasets associated with a specific tag."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT d.IDENTIFIER, d.DATA_NAME, d.CATEGORY, d.TOPIC
                FROM datasets d
                JOIN tag_dataset td ON d.IDENTIFIER = td.IDENTIFIER
                WHERE td.ASSOCIATED_TAG = %s
            """, (tag,))
            rows = cursor.fetchall()

        if not rows:
            raise HTTPException(status_code=404, detail=f"No datasets found for tag: {tag}")

        return [
            {"identifier": r[0], "data_name": r[1], "category": r[2], "topic": r[3]}
            for r in rows
        ]
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  8. TOTAL DATASETS SUMMARY
# ─────────────────────────────────────────────
@app.get("/datasets/summary/by-organization", tags=["Summary"])
def summary_by_organization():
    """Total number of datasets contributed by each organization."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT Organisation_name, COUNT(*) AS total FROM datasets GROUP BY Organisation_name ORDER BY total DESC")
            rows = cursor.fetchall()
        return [{"organisation": r[0], "total": r[1]} for r in rows]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


@app.get("/datasets/summary/by-topic", tags=["Summary"])
def summary_by_topic():
    """Total number of datasets by topic."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT TOPIC, COUNT(*) AS total FROM datasets GROUP BY TOPIC ORDER BY total DESC")
            rows = cursor.fetchall()
        return [{"topic": r[0], "total": r[1]} for r in rows]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


@app.get("/datasets/summary/by-format", tags=["Summary"])
def summary_by_format():
    """Total number of datasets by format."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT TYPEFORMAT, COUNT(*) AS total FROM dataset_format GROUP BY TYPEFORMAT ORDER BY total DESC")
            rows = cursor.fetchall()
        return [{"format": r[0], "total": r[1]} for r in rows]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


@app.get("/datasets/summary/by-org-type", tags=["Summary"])
def summary_by_org_type():
    """Total number of datasets by organization type."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT o.Org_type, COUNT(*) AS total
                FROM datasets d
                JOIN organization o ON d.Organisation_name = o.Organisation_name
                GROUP BY o.Org_type
                ORDER BY total DESC
            """)
            rows = cursor.fetchall()
        return [{"org_type": r[0], "total": r[1]} for r in rows]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  9. TOP 5 DATASETS BY NUMBER OF USERS
# ─────────────────────────────────────────────
@app.get("/datasets/top5-by-users", tags=["Datasets"])
def top_5_datasets_by_users():
    """View the top 5 datasets with the most users."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT ud.IDENTIFIER, d.DATA_NAME, COUNT(*) AS user_count
                FROM user_dataset ud
                JOIN datasets d ON ud.IDENTIFIER = d.IDENTIFIER
                GROUP BY ud.IDENTIFIER, d.DATA_NAME
                ORDER BY user_count DESC
                LIMIT 5
            """)
            rows = cursor.fetchall()

        return [
            {"rank": i+1, "identifier": r[0], "data_name": r[1], "user_count": r[2]}
            for i, r in enumerate(rows)
        ]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  10. USAGE DISTRIBUTION BY PROJECT TYPE
# ─────────────────────────────────────────────
@app.get("/projects/usage-distribution", tags=["Projects"])
def usage_by_project_type():
    """Show the distribution of dataset usage by project type."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT PROJECT_CATEGORY, COUNT(*) AS usage_count
                FROM project
                GROUP BY PROJECT_CATEGORY
                ORDER BY usage_count DESC
            """)
            rows = cursor.fetchall()

        return [{"project_type": r[0], "usage_count": r[1]} for r in rows]
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


# ─────────────────────────────────────────────
#  11. TOP 10 TAGS BY PROJECT TYPE
# ─────────────────────────────────────────────
@app.get("/projects/{project_type}/top-tags", tags=["Projects"])
def top_10_tags_by_project_type(project_type: str):
    """Show the top 10 tags associated with a given project type."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT td.ASSOCIATED_TAG, COUNT(*) AS tag_count
                FROM project p
                JOIN tag_dataset td ON p.IDENTIFIER = td.IDENTIFIER
                WHERE p.PROJECT_CATEGORY = %s
                GROUP BY td.ASSOCIATED_TAG
                ORDER BY tag_count DESC
                LIMIT 10
            """, (project_type,))
            rows = cursor.fetchall()

        if not rows:
            raise HTTPException(status_code=404, detail=f"No tags found for project type: {project_type}")

        return [
            {"rank": i+1, "tag": r[0], "count": r[1]}
            for i, r in enumerate(rows)
        ]
    except HTTPException:
        raise
    except pymysql.MySQLError as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()
