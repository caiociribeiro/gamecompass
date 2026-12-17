"""O cliente envia identidades e preferências, nunca notas ou requisitos."""

import unicodedata
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

JOINERS = '\u200c\u200d'  # juntam emojis e letras de alguns idiomas; sozinhos não mostram nada


def visible_text(value: str) -> str:
    """Recusa quebras de linha, nulos e caracteres invisíveis, que servem para esconder ou inverter o texto."""
    kinds = [unicodedata.category(char) for char in value if char not in JOINERS]
    if not kinds or any(kind in ('Cc', 'Cf', 'Zl', 'Zp') for kind in kinds):
        raise ValueError('Use só letras, números e símbolos visíveis.')
    return value


SteamID = Annotated[str, StringConstraints(strict=True, pattern=r'^[1-9][0-9]{0,9}$')]
Name = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=160), AfterValidator(visible_text)]
Preference = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=80), AfterValidator(visible_text)]


class HardwareInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cpuId: Name
    gpuId: Name
    ramGb: Annotated[int, Field(strict=True, ge=1, le=8192)]
    os: Literal['Windows', 'Linux', 'macOS']
    windowsVersion: Literal['10', '11'] | None = None


class ComparisonInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    anchorIds: list[SteamID] = Field(default_factory=list, max_length=3)
    genres: list[Preference] = Field(default_factory=list, max_length=20)
    themes: list[Preference] = Field(default_factory=list, max_length=20)
    hardware: HardwareInput | None = None

    @field_validator('anchorIds')
    @classmethod
    def distinct_anchors(cls, value):
        if len(set(value)) != len(value):
            raise ValueError('Os jogos âncora devem ser diferentes.')
        return value


class RecommendationInput(ComparisonInput):
    anchorIds: list[SteamID] = Field(min_length=3, max_length=3)
    genres: list[Preference] = Field(min_length=1, max_length=20)
    themes: list[Preference] = Field(min_length=1, max_length=20)
    hardware: HardwareInput

    @model_validator(mode='after')
    def complete_windows_profile(self):
        if self.hardware.os == 'Windows' and self.hardware.windowsVersion is None:
            raise ValueError('Informe a versão do Windows salva no perfil.')
        return self
