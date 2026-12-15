from datetime import timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.features.user import codes, controller, session, security
from app.features.user.schemas import (
    Confirmation, Enrollment, Invitation, PasswordChange, Profile, Recovery,
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
    UserUpdate,
)
from database.database import get_db
from database.models import AccountCode, RefreshToken, User

def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/users", dependencies=[Depends(no_store)])
browser = APIRouter(prefix="/session", dependencies=[Depends(session.browser_origin)])


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login(
    request: Request,
    login_data: LoginRequest,
    db: Session = Depends(get_db),
):
    with session.attempts.check(request, login_data.email):
        return controller.login_controller(db=db, login_data=login_data, client=security.label(request))


@router.post("/refresh", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def refresh_token(
    request: Request,
    refresh_data: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    with session.attempts.check(request):
        return controller.refresh_token_controller(db, refresh_data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    logout_data: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    controller.logout_controller(
        db=db,
        refresh_token_str=logout_data.refresh_token,
    )


@router.get("/setup")
def setup_status(db: Session = Depends(get_db)):
    return {"needs_setup": codes.empty(db)}


@browser.post("/setup", status_code=201, response_model=UserResponse)
def setup(request: Request, data: Enrollment, db: Session = Depends(get_db)):
    with session.attempts.check(request, "setup"):
        return codes.enroll(db, "setup", data)


@browser.post("/join", status_code=201, response_model=UserResponse)
def join(request: Request, data: Enrollment, db: Session = Depends(get_db)):
    with session.attempts.check(request, "join:" + data.email):
        return codes.enroll(db, "invite", data)


@browser.post("/reset", status_code=204)
def recover(request: Request, data: Recovery, db: Session = Depends(get_db)):
    with session.attempts.check(request, "reset:" + data.email):
        codes.reset(db, data)


@browser.post("/resume")
def resume(request: Request, response: Response, db: Session = Depends(get_db)):
    with session.attempts.check(request):
        tokens = controller.resume_browser(db, session.cookie_token(request))
    return session.browser_tokens(request, response, tokens)


@browser.post("/login")
def browser_login(request: Request, response: Response, data: LoginRequest, db: Session = Depends(get_db)):
    tokens = login(request, data, db)
    return session.browser_tokens(request, response, tokens)


@browser.post("/refresh")
def browser_refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    with session.attempts.check(request):
        tokens = controller.refresh_token_controller(db, session.cookie_token(request))
    return session.browser_tokens(request, response, tokens)


@browser.post("/logout", status_code=204)
def browser_logout(request: Request, response: Response, db: Session = Depends(get_db)):
    controller.logout_controller(db, session.cookie_token(request))
    response.delete_cookie(session.COOKIE, path=session.PATH, httponly=True, samesite="strict")


router.include_router(browser)
router.include_router(security.router)


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_current_user_profile(
    current_user: User = Depends(controller.get_current_user),
):
    return current_user


@router.patch("/me", response_model=UserResponse)
def edit_profile(data: Profile, db: Session = Depends(get_db), actor: User = Depends(controller.get_current_user)):
    db.execute(update(User).where(User.id == actor.id).values(name=data.name))
    db.commit()
    return db.get(User, actor.id)


@router.post("/me/password", status_code=204)
def change_password(request: Request, data: PasswordChange, db: Session = Depends(get_db),
                    actor: User = Depends(controller.get_current_user)):
    with session.attempts.check(request, actor.email):
        controller.reauthenticate(db, actor, data.current_password)
        if data.current_password == data.password:
            raise HTTPException(400, "Choose a different password.")
        db.execute(update(User).where(User.id == actor.id).values(password_hash=controller.hash_password(data.password)))
        codes.invalidate(db, actor.id)
        db.commit()


@router.delete("/me/sessions", status_code=204)
def sign_out_everywhere(db: Session = Depends(get_db), actor: User = Depends(controller.get_current_user)):
    db.execute(update(RefreshToken).where(RefreshToken.user_id == actor.id).values(revoked=True))
    db.commit()


@router.post("/invitations", status_code=201)
def invite(request: Request, data: Invitation, db: Session = Depends(get_db),
           admin: User = Depends(controller.require_admin)):
    with session.attempts.check(request, admin.email):
        controller.reauthenticate(db, admin, data.current_password)
        row, code = codes.issue(db, "invite", data.email, admin.id)
        result = dict(id=row.id, email=row.email, code=code, expires_at=row.expires_at.replace(tzinfo=timezone.utc))
        db.commit()
        return result


@router.get("/invitations")
def invitations(db: Session = Depends(get_db), admin: User = Depends(controller.require_admin)):
    rows = db.scalars(select(AccountCode).where(AccountCode.purpose == "invite", AccountCode.expires_at > codes.now())
                      .order_by(AccountCode.expires_at.desc()))
    return [dict(id=row.id, email=row.email, expires_at=row.expires_at.replace(tzinfo=timezone.utc)) for row in rows]


@router.delete("/invitations/{key}", status_code=204)
def revoke_invitation(key: UUID, db: Session = Depends(get_db), admin: User = Depends(controller.require_admin)):
    db.execute(delete(AccountCode).where(AccountCode.purpose == "invite", AccountCode.id == key))
    db.commit()


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    request: Request,
    user_in: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(controller.require_admin),
):
    with session.attempts.check(request, admin.email):
        controller.reauthenticate(db, admin, user_in.current_password)
        return controller.create_user_controller(db=db, user_in=user_in)


@router.get("/", response_model=list[UserResponse], status_code=status.HTTP_200_OK)
def get_users(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    admin: User = Depends(controller.require_admin),
):
    return controller.get_users_controller(db=db, skip=skip, limit=limit)


@router.get("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(controller.require_admin),
):
    return controller.get_user_by_id_controller(db=db, user_id=user_id)


@router.put("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
@router.patch("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
def update_user(
    request: Request,
    user_id: UUID,
    user_in: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(controller.require_admin),
):
    if user_in.email is not None or user_in.password is not None:
        with session.attempts.check(request, admin.email):
            controller.reauthenticate(db, admin, user_in.current_password or "")
    return controller.update_user_controller(db=db, user_id=user_id, user_in=user_in, actor=admin)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    request: Request,
    data: Confirmation,
    user_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(controller.require_admin),
):
    with session.attempts.check(request, admin.email):
        controller.reauthenticate(db, admin, data.current_password)
        controller.delete_user_controller(db=db, user_id=user_id, actor=admin)
