-- habilita módulo GIST para a constraint sem_conflito_de_agendamento

CREATE EXTENSION IF NOT EXISTS btree_gist;

-- habilita extensões de uuid

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";


CREATE TYPE categoria_servico_enum AS ENUM ('consulta', 'vacina', 'cirurgia');
CREATE TYPE status_agendamento_enum AS ENUM ('agendado', 'concluido', 'cancelado');

-- tabela usuarios (IAM BASE)

CREATE TABLE usuarios (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nome VARCHAR(150) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    senha_hash VARCHAR(255) NOT NULL,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    
    -- LGPD / Auditoria S09
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES usuarios(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES usuarios(id) ON DELETE SET NULL
);

CREATE INDEX idx_usuarios_email ON usuarios(email);

-- tabelas de papéis e RBAC N:M flexível

CREATE TABLE papeis (
    id SMALLSERIAL PRIMARY KEY,
    nome VARCHAR(50) UNIQUE NOT NULL -- 'admin', 'profissional', 'tutor'
);

CREATE TABLE usuarios_papeis (
    usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    papel_id SMALLINT NOT NULL REFERENCES papeis(id) ON DELETE CASCADE,
    PRIMARY KEY (usuario_id, papel_id)
);

-- inserção padrão dos papéis gerais de usuário
INSERT INTO papeis (nome) VALUES ('admin'), ('profissional'), ('tutor')
ON CONFLICT (nome) DO NOTHING;

-- tabela clientes

CREATE TABLE tutores (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    usuario_id UUID UNIQUE NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    cpf VARCHAR(14) UNIQUE NOT NULL,
    telefone VARCHAR(20) NOT NULL,
    endereco TEXT,
    
    -- LGPD / Auditoria S09
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES usuarios(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES usuarios(id) ON DELETE SET NULL
);

-- tabela profissionais (cirurgioes ou nao)

CREATE TABLE profissionais (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    usuario_id UUID UNIQUE NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    crmv VARCHAR(20) UNIQUE NOT NULL,
    is_cirurgiao BOOLEAN NOT NULL DEFAULT FALSE,
    bio TEXT,
    
    -- LGPD / Auditoria S09
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES usuarios(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES usuarios(id) ON DELETE SET NULL
);

-- tabela pets

CREATE TABLE pets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tutor_id UUID NOT NULL REFERENCES tutores(id) ON DELETE CASCADE,
    nome VARCHAR(100) NOT NULL,
    especie VARCHAR(50) NOT NULL,
    raca VARCHAR(50),
    dt_nascimento DATE,
    peso_kg NUMERIC(5, 2),
    
    -- LGPD 
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES usuarios(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES usuarios(id) ON DELETE SET NULL
);

CREATE INDEX idx_pets_tutor_id ON pets(tutor_id);

-- tabela serviços

CREATE TABLE servicos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nome VARCHAR(100) NOT NULL,
    categoria categoria_servico_enum NOT NULL,
    duracao_minutos_padrao INTEGER NOT NULL DEFAULT 30,
    exige_cirurgiao BOOLEAN NOT NULL DEFAULT FALSE,
    requer_retorno BOOLEAN NOT NULL DEFAULT FALSE,
    
    -- LGPD / Auditoria S09
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES usuarios(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES usuarios(id) ON DELETE SET NULL
);

-- tabela agendamentos

CREATE TABLE agendamentos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tutor_id UUID NOT NULL REFERENCES tutores(id) ON DELETE CASCADE,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE CASCADE,
    pet_id UUID NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    servico_id UUID NOT NULL REFERENCES servicos(id) ON DELETE RESTRICT,
    
    dt_inicio TIMESTAMPTZ NOT NULL,
    dt_fim TIMESTAMPTZ NOT NULL,
    status status_agendamento_enum NOT NULL DEFAULT 'agendado',
    observacoes TEXT,
    agendamento_origem_id UUID REFERENCES agendamentos(id) ON DELETE SET NULL,
    
    -- LGPD 
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES usuarios(id) ON DELETE SET NULL,
    updated_by UUID REFERENCES usuarios(id) ON DELETE SET NULL
);

CREATE INDEX idx_agendamentos_tutor_id ON agendamentos(tutor_id);
CREATE INDEX idx_agendamentos_profissional_id ON agendamentos(profissional_id);
CREATE INDEX idx_agendamentos_dt_inicio ON agendamentos(dt_inicio);

-- constraint anti conflito de agendamento em horários concomitantes

ALTER TABLE agendamentos
ADD CONSTRAINT sem_conflito_de_agendamento
EXCLUDE USING gist (
    profissional_id WITH =,
    tstzrange(dt_inicio, dt_fim, '[)') WITH &&
) WHERE (status = 'agendado');