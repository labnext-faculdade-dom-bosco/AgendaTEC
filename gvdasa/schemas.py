"""Modelos das respostas da GVDASA (portal da faculdade).

Os nomes em inglês são do projeto; `validation_alias` guarda o nome que a
GVDASA manda. Campos que a GVDASA mandar a mais são ignorados.

Conferido com respostas reais em 27/12/2026: os campos de Student, Teacher e
TeacherClass. Os itens de DisciplinasCursando e PessoaContatos vieram vazios
nessa conferência, então StudentDiscipline e Contact seguem os nomes que o
código já lia. Por isso os campos de StudentDiscipline são obrigatórios: se o
nome real for outro, a consulta falha em vez de devolver disciplinas vazias.
"""
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

# Situação que indica que o aluno está cursando a disciplina.
ATTENDING = "Cursando"

# Tipo de contato que traz o celular do aluno.
MOBILE_CONTACT_TYPE = "Telef. Celular"


def _clean(value):
    """A GVDASA manda textos com espaços sobrando e, às vezes, null."""
    if value is None:
        return ""
    return value.strip() if isinstance(value, str) else value


Text = Annotated[str, BeforeValidator(_clean)]


def _list(value):
    return [] if value is None else value


class GvdasaResult(BaseModel):
    """Base do retorno das consultas do GvdasaService.

    Cada consulta tem o seu resultado (StudentResult, TeacherResult), que
    acrescenta `data`: o modelo da consulta se `ok`, ou None, com o motivo em `error`.
    """
    ok: bool
    error: str | None = None


class GvdasaModel(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class StudentDiscipline(GvdasaModel):
    """Disciplina na matrícula do aluno.

    Os três campos são obrigatórios de propósito: o login apaga as matrículas
    que não vierem aqui, então um item sem eles (por exemplo, se a GVDASA mudar
    o nome de um campo) precisa falhar a consulta, e não virar texto vazio.
    """
    code: Text = Field(validation_alias="Descricao", description="Código da turma na GVDASA")
    name: Text = Field(validation_alias="DescricaoDisciplina")
    situation: Text = Field(validation_alias="SituacaoNaTurma", description='Ex.: "Cursando"')

    @property
    def attending(self) -> bool:
        return self.situation == ATTENDING


class Contact(GvdasaModel):
    """Contato do aluno (telefone, e-mail...)."""
    type: Text = Field(default="", validation_alias="TipoContatoDescricao")
    value: Text = Field(default="", validation_alias="Contato")


class Student(GvdasaModel):
    person_code: Text = Field(default="", validation_alias="CodigoPessoa")
    registration: Text = Field(default="", validation_alias="NumeroAluno", description="Matrícula")
    name: Text = Field(default="", validation_alias="NomeAluno")
    situation: Text = Field(default="", validation_alias="Situacao", description="Situação do aluno no curso")
    disciplines: Annotated[list[StudentDiscipline], BeforeValidator(_list)] = Field(
        default_factory=list, validation_alias="DisciplinasCursando"
    )
    contacts: Annotated[list[Contact], BeforeValidator(_list)] = Field(
        default_factory=list, validation_alias="PessoaContatos"
    )


class TeacherClass(GvdasaModel):
    """Turma que o professor ministra no período."""
    class_id: int | None = Field(default=None, validation_alias="codigo_turma")
    teacher_id: int | None = Field(default=None, validation_alias="codigo_professor")
    # Obrigatórios pelo mesmo motivo de StudentDiscipline: o login desvincula o
    # professor das disciplinas que não vierem aqui.
    code: Text = Field(validation_alias="Descricao", description="Código da turma na GVDASA")
    name: Text = Field(validation_alias="DescricaoDisciplina")


class Teacher(GvdasaModel):
    code: Text = Field(default="", validation_alias="Codigo")
    name: Text = Field(default="", validation_alias="NomeProfessor")
    email: Text = Field(default="", validation_alias="EmailProfessor")
    classes: Annotated[list[TeacherClass], BeforeValidator(_list)] = Field(
        default_factory=list, validation_alias="turmasperiodo"
    )


class StudentResult(GvdasaResult):
    data: Student | None = None


class TeacherResult(GvdasaResult):
    data: Teacher | None = None
