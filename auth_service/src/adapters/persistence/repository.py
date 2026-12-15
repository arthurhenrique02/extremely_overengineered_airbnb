from uuid import UUID

from auth_service.src.adapters.persistence.models._sqlalchemy.refresh_token import (
    RefreshTokenModel,
)
from auth_service.src.adapters.persistence.models._sqlalchemy.user import UserModel
from auth_service.src.domain.exceptions import (
    UserAlreadyExistsError,
    UserNotFoundError,
)
from auth_service.src.domain.models.refresh_token import RefreshToken
from auth_service.src.domain.models.user import User
from auth_service.src.domain.ports.token_ports import RefreshTokenRepositoryPort
from auth_service.src.domain.ports.user_ports import UserRepositoryPort
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select


class SqlAlchemyUserRepository(UserRepositoryPort):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, user: User) -> User:
        model = UserModel(**user.model_dump(exclude={"created_at", "updated_at"}))
        self.session.add(model)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            # unique violation on email/username (race-safe, unlike a pre-check).
            # Roll back the poisoned transaction so the session is reusable.
            await self.session.rollback()
            raise UserAlreadyExistsError("user already exists") from exc
        await self.session.refresh(model)
        return User.model_validate(model)

    async def update(self, user_id: UUID, user: User) -> User:
        model = await self.session.get(UserModel, user_id)
        if model is None:
            raise UserNotFoundError(f"user '{user_id}' not found")

        for field, value in user.model_dump(
            exclude={"id", "created_at", "updated_at"}
        ).items():
            setattr(model, field, value)

        await self.session.flush()
        await self.session.refresh(model)
        return User.model_validate(model)

    async def delete(self, user_id: UUID) -> None:
        model = await self.session.get(UserModel, user_id)
        if model is None:
            raise UserNotFoundError(f"user '{user_id}' not found")
        await self.session.delete(model)
        await self.session.flush()

    async def get_by_id(self, user_id: UUID) -> User | None:
        model = await self.session.get(UserModel, user_id)
        return User.model_validate(model) if model else None

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(
            select(UserModel).where(UserModel.email == email)
        )
        model = result.scalars().first()
        return User.model_validate(model) if model else None

    async def get_by_username(self, username: str) -> User | None:
        result = await self.session.execute(
            select(UserModel).where(UserModel.username == username)
        )
        model = result.scalars().first()
        return User.model_validate(model) if model else None

    async def exists(self, email: str) -> bool:
        result = await self.session.execute(
            select(UserModel.id).where(UserModel.email == email)
        )
        return result.scalars().first() is not None


class SqlAlchemyRefreshTokenRepository(RefreshTokenRepositoryPort):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, token: RefreshToken) -> None:
        self.session.add(RefreshTokenModel(**token.model_dump(exclude={"created_at"})))
        await self.session.flush()

    async def get_by_jti(self, jti: UUID) -> RefreshToken | None:
        model = await self.session.get(RefreshTokenModel, jti)
        return RefreshToken.model_validate(model) if model else None

    async def mark_used(self, jti: UUID) -> None:
        model = await self.session.get(RefreshTokenModel, jti)
        if model is not None:
            model.used = True
            await self.session.flush()

    async def revoke_family(self, family_id: UUID) -> None:
        # Reuse-detection is security-critical and terminal for the request
        # (the caller raises TokenReuseError right after). Commit here so the
        # revocation survives FastAPI's error-path teardown of the session.
        await self.session.execute(
            update(RefreshTokenModel)
            .where(RefreshTokenModel.family_id == family_id)
            .values(revoked=True)
        )
        await self.session.commit()
