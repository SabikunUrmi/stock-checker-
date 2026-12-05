import logging
import uuid

import jwt
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.modules.auth.models import User
from app.modules.auth.repositories import UserRepository
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, session: AsyncSession, users: UserRepository):
        self.session = session
        self.users = users

    async def register(self, data: RegisterRequest) -> User:
        if await self.users.get_by_email(data.email):
            raise ConflictError("An account with this email already exists")
        user = User(
            email=data.email,
            full_name=data.full_name,
            password_hash=hash_password(data.password),
        )
        try:
            await self.users.add(user)
            await self.session.commit()
        except IntegrityError:  # lost a race on the unique email index
            await self.session.rollback()
            raise ConflictError("An account with this email already exists") from None
        logger.info("user registered", extra={"user_id": str(user.id)})
        return user

    async def login(self, data: LoginRequest) -> TokenResponse:
        user = await self.users.get_by_email(data.email)
        # Always run a hash verification so timing doesn't reveal which emails exist.
        ok = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
        if not user or not ok or not user.is_active:
            raise AuthenticationError("Incorrect email or password")
        if needs_rehash(user.password_hash):
            await self.users.update_password_hash(user.id, hash_password(data.password))
            await self.session.commit()
        token, expires_in = create_access_token(user.id, user.token_version)
        return TokenResponse(access_token=token, expires_in=expires_in)

    async def authenticate_token(self, token: str) -> User:
        try:
            payload = decode_access_token(token)
            user_id = uuid.UUID(payload["sub"])
            token_version = int(payload["tv"])
        except (jwt.PyJWTError, ValueError, KeyError, TypeError):
            raise AuthenticationError() from None
        user = await self.users.get_by_id(user_id)
        if not user or not user.is_active or user.token_version != token_version:
            raise AuthenticationError()
        return user

    async def logout(self, user: User) -> None:
        """Invalidate all tokens previously issued to this user."""
        await self.users.bump_token_version(user.id)
        await self.session.commit()
