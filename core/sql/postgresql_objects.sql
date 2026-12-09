CREATE OR REPLACE VIEW core_vw_utilizadores_pendentes AS
SELECT
    u.id,
    u.email,
    CASE
        WHEN c.utilizador_id IS NOT NULL THEN c.nome
        ELSE col.nome
    END AS nome,
    CASE
        WHEN c.utilizador_id IS NOT NULL THEN 'Cliente'
        ELSE 'Colaborador'
    END AS perfil,
    u.criado_em
FROM utilizador AS u
LEFT JOIN cliente AS c ON c.utilizador_id = u.id
LEFT JOIN colaborador AS col ON col.utilizador_id = u.id
LEFT JOIN administrador AS adm ON adm.utilizador_id = u.id
WHERE
    NOT u.ativo
    AND adm.utilizador_id IS NULL
    AND (
        (
            c.utilizador_id IS NOT NULL
            AND NOT c.ativo
            AND col.utilizador_id IS NULL
        )
        OR (
            c.utilizador_id IS NULL
            AND col.utilizador_id IS NOT NULL
            AND NOT col.ativo
        )
    );

DROP VIEW IF EXISTS core_vw_trabalhos_detalhe;
CREATE VIEW core_vw_trabalhos_detalhe AS
SELECT
    t.id,
    t.encomenda_id,
    e.cliente_id,
    c.utilizador_id AS cliente_utilizador_id,
    c.nome AS cliente_nome,
    e.paciente_nome,
    e.paciente_idade,
    e.paciente_sexo,
    t.tipo_trabalho_id,
    tt.nome AS tipo_trabalho_nome,
    t.natureza,
    CASE
        WHEN e.estado = 'pendente' AND e.data_aceitacao IS NULL THEN 'Em Avaliação'
        ELSE t.estado
    END AS estado,
    t.justificacao_standby,
    t.cor,
    t.data_limite,
    t.data_proxima_consulta,
    t.data_finalizacao,
    t.observacoes,
    t.criado_em,
    t.atualizado_em,
    COALESCE(
        jsonb_agg(DISTINCT m.nome) FILTER (WHERE m.id IS NOT NULL),
        '[]'::jsonb
    ) AS materiais
FROM trabalho AS t
JOIN encomenda AS e ON e.id = t.encomenda_id
JOIN cliente AS c ON c.id = e.cliente_id
JOIN tipo_trabalho AS tt ON tt.id = t.tipo_trabalho_id
LEFT JOIN trabalho_material AS tm ON tm.trabalho_id = t.id
LEFT JOIN material AS m ON m.id = tm.material_id
GROUP BY
    t.id,
    e.id,
    c.id,
    tt.id;

CREATE OR REPLACE VIEW core_vw_encomendas_recepcao AS
SELECT
    e.id AS encomenda_id,
    e.cliente_id,
    c.nome AS cliente_nome,
    e.criada_por,
    e.paciente_nome,
    e.paciente_idade,
    e.paciente_sexo,
    e.estado,
    e.data_criacao,
    e.data_aceitacao
FROM encomenda AS e
JOIN cliente AS c ON c.id = e.cliente_id
WHERE e.estado = 'pendente'
    AND e.data_aceitacao IS NULL;

CREATE OR REPLACE VIEW core_vw_historico_etapas AS
SELECT
    re.id AS registo_id,
    et.trabalho_id,
    et.id AS etapa_id,
    re.nome_etapa_snapshot AS etapa,
    re.resultado,
    COALESCE(encaminhado.nome, responsavel.nome) AS colaborador,
    re.data_inicio,
    re.data_fim,
    re.justificacao_standby
FROM registo_etapa AS re
JOIN etapa_trabalho AS et ON et.id = re.etapa_trabalho_id
JOIN colaborador AS responsavel ON responsavel.utilizador_id = re.colaborador_id
LEFT JOIN colaborador AS encaminhado
    ON encaminhado.utilizador_id = re.encaminhado_para;

CREATE OR REPLACE FUNCTION core_criar_trabalho(
    p_cliente_id bigint,
    p_utilizador_id bigint,
    p_paciente_nome text,
    p_paciente_idade integer,
    p_paciente_sexo text,
    p_tipo_trabalho text,
    p_natureza text,
    p_materiais text[],
    p_material text,
    p_cor text,
    p_observacoes text,
    p_data_limite date,
    p_data_proxima_consulta date,
    p_prioridade text,
    p_dentes integer[]
)
RETURNS TABLE (trabalho_id bigint, encomenda_id bigint, tipo_trabalho_id bigint)
LANGUAGE plpgsql
AS $$
DECLARE
    v_now timestamptz := CURRENT_TIMESTAMP;
    v_work_type_name text := COALESCE(NULLIF(BTRIM(p_tipo_trabalho), ''), 'Não especificado');
    v_nature text := COALESCE(NULLIF(BTRIM(p_natureza), ''), 'Não especificada');
    v_patient_name text := COALESCE(NULLIF(BTRIM(p_paciente_nome), ''), 'Paciente por identificar');
    v_observations text := BTRIM(COALESCE(p_observacoes, ''));
    v_order_id bigint;
    v_work_id bigint;
    v_work_type_id bigint;
    v_material_name text;
    v_material_id bigint;
    v_materials_seen text[] := ARRAY[]::text[];
BEGIN
    SELECT tt.id
    INTO v_work_type_id
    FROM tipo_trabalho AS tt
    WHERE LOWER(tt.nome) = LOWER(v_work_type_name)
    ORDER BY tt.id
    LIMIT 1;

    IF v_work_type_id IS NULL THEN
        INSERT INTO tipo_trabalho (nome, descricao, ativo)
        VALUES (v_work_type_name, NULL, true)
        RETURNING id INTO v_work_type_id;
    END IF;

    INSERT INTO encomenda (
        cliente_id,
        criada_por,
        aceite_por,
        paciente_nome,
        paciente_idade,
        paciente_sexo,
        estado,
        data_criacao,
        data_aceitacao
    )
    VALUES (
        p_cliente_id,
        p_utilizador_id,
        p_utilizador_id,
        v_patient_name,
        p_paciente_idade,
        COALESCE(p_paciente_sexo, 'outro'),
        'aceite',
        v_now,
        v_now
    )
    RETURNING id INTO v_order_id;

    IF p_prioridade = 'Urgente' THEN
        v_observations := BTRIM('[Urgente] ' || v_observations);
    END IF;

    INSERT INTO trabalho (
        encomenda_id,
        tipo_trabalho_id,
        natureza,
        estado,
        cor,
        data_limite,
        data_proxima_consulta,
        observacoes,
        criado_em,
        atualizado_em
    )
    VALUES (
        v_order_id,
        v_work_type_id,
        v_nature,
        'em_progresso',
        NULLIF(BTRIM(p_cor), ''),
        p_data_limite,
        p_data_proxima_consulta,
        NULLIF(v_observations, ''),
        v_now,
        v_now
    )
    RETURNING id INTO v_work_id;

    INSERT INTO etapa_trabalho (
        trabalho_id,
        template_etapa_id,
        nome,
        ordem,
        estado,
        ativa,
        criada_em,
        atualizada_em
    )
    SELECT
        v_work_id,
        te.id,
        te.nome_etapa,
        te.ordem,
        'pendente',
        te.ativa,
        v_now,
        v_now
    FROM template_etapa AS te
    WHERE te.tipo_trabalho_id = v_work_type_id
    ORDER BY te.ordem, te.id;

    FOREACH v_material_name IN ARRAY COALESCE(p_materiais, ARRAY[]::text[])
    LOOP
        v_material_name := NULLIF(BTRIM(v_material_name), '');
        IF v_material_name IS NULL
            OR LOWER(v_material_name) = ANY(v_materials_seen)
        THEN
            CONTINUE;
        END IF;

        v_materials_seen := ARRAY_APPEND(v_materials_seen, LOWER(v_material_name));
        INSERT INTO material (nome, ativo)
        VALUES (v_material_name, true)
        ON CONFLICT (nome) DO UPDATE SET nome = EXCLUDED.nome
        RETURNING id INTO v_material_id;

        INSERT INTO trabalho_material (trabalho_id, material_id)
        VALUES (v_work_id, v_material_id)
        ON CONFLICT DO NOTHING;
    END LOOP;

    v_material_name := NULLIF(BTRIM(p_material), '');
    IF v_material_name IS NOT NULL
        AND LOWER(v_material_name) <> ALL(v_materials_seen)
    THEN
        INSERT INTO material (nome, ativo)
        VALUES (v_material_name, true)
        ON CONFLICT (nome) DO UPDATE SET nome = EXCLUDED.nome
        RETURNING id INTO v_material_id;

        INSERT INTO trabalho_material (trabalho_id, material_id)
        VALUES (v_work_id, v_material_id)
        ON CONFLICT DO NOTHING;
    END IF;

    INSERT INTO trabalho_dente (trabalho_id, numero_dente)
    SELECT v_work_id, tooth_number
    FROM UNNEST(COALESCE(p_dentes, ARRAY[]::integer[])) AS teeth(tooth_number)
    ON CONFLICT DO NOTHING;

    RETURN QUERY SELECT v_work_id, v_order_id, v_work_type_id;
END;
$$;

CREATE OR REPLACE FUNCTION core_touch_atualizado_em()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.atualizado_em := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION core_touch_atualizada_em()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.atualizada_em := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS core_touch_utilizador ON utilizador;
CREATE TRIGGER core_touch_utilizador
BEFORE UPDATE ON utilizador
FOR EACH ROW
EXECUTE FUNCTION core_touch_atualizado_em();

DROP TRIGGER IF EXISTS core_touch_trabalho ON trabalho;
CREATE TRIGGER core_touch_trabalho
BEFORE UPDATE ON trabalho
FOR EACH ROW
EXECUTE FUNCTION core_touch_atualizado_em();

DROP TRIGGER IF EXISTS core_touch_nota ON nota;
CREATE TRIGGER core_touch_nota
BEFORE UPDATE ON nota
FOR EACH ROW
EXECUTE FUNCTION core_touch_atualizada_em();

DROP TRIGGER IF EXISTS core_touch_etapa_trabalho ON etapa_trabalho;
CREATE TRIGGER core_touch_etapa_trabalho
BEFORE UPDATE ON etapa_trabalho
FOR EACH ROW
EXECUTE FUNCTION core_touch_atualizada_em();

CREATE OR REPLACE FUNCTION core_aprovar_utilizador_pendente(p_utilizador_id bigint)
RETURNS boolean
LANGUAGE plpgsql
AS $$
DECLARE
    v_user_active boolean;
    v_is_admin boolean;
    v_client_exists boolean;
    v_client_pending boolean;
    v_collaborator_exists boolean;
    v_collaborator_pending boolean;
BEGIN
    SELECT
        u.ativo,
        EXISTS (
            SELECT 1
            FROM administrador AS a
            WHERE a.utilizador_id = u.id
        ),
        EXISTS (
            SELECT 1
            FROM cliente AS c
            WHERE c.utilizador_id = u.id
        ),
        EXISTS (
            SELECT 1
            FROM cliente AS c
            WHERE c.utilizador_id = u.id AND NOT c.ativo
        ),
        EXISTS (
            SELECT 1
            FROM colaborador AS c
            WHERE c.utilizador_id = u.id
        ),
        EXISTS (
            SELECT 1
            FROM colaborador AS c
            WHERE c.utilizador_id = u.id AND NOT c.ativo
        )
    INTO
        v_user_active,
        v_is_admin,
        v_client_exists,
        v_client_pending,
        v_collaborator_exists,
        v_collaborator_pending
    FROM utilizador AS u
    WHERE u.id = p_utilizador_id
    FOR UPDATE;

    IF NOT FOUND
        OR v_user_active
        OR v_is_admin
        OR (v_client_pending::integer + v_collaborator_pending::integer) <> 1
        OR (v_client_exists AND NOT v_client_pending)
        OR (v_collaborator_exists AND NOT v_collaborator_pending)
    THEN
        RETURN false;
    END IF;

    UPDATE cliente
    SET ativo = true
    WHERE utilizador_id = p_utilizador_id AND NOT ativo;

    UPDATE colaborador
    SET ativo = true
    WHERE utilizador_id = p_utilizador_id AND NOT ativo;

    UPDATE utilizador
    SET ativo = true,
        atualizado_em = CURRENT_TIMESTAMP
    WHERE id = p_utilizador_id;

    RETURN true;
END;
$$;

CREATE OR REPLACE FUNCTION core_rejeitar_utilizador_pendente(p_utilizador_id bigint)
RETURNS boolean
LANGUAGE plpgsql
AS $$
DECLARE
BEGIN
    PERFORM 1
    FROM utilizador AS u
    WHERE u.id = p_utilizador_id
        AND NOT u.ativo
        AND NOT EXISTS (
            SELECT 1
            FROM administrador AS a
            WHERE a.utilizador_id = u.id
        )
        AND (
            (
                EXISTS (
                    SELECT 1
                    FROM cliente AS c
                    WHERE c.utilizador_id = u.id AND NOT c.ativo
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM cliente AS c
                    WHERE c.utilizador_id = u.id AND c.ativo
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM colaborador AS c
                    WHERE c.utilizador_id = u.id
                )
            )
            OR (
                EXISTS (
                    SELECT 1
                    FROM colaborador AS c
                    WHERE c.utilizador_id = u.id AND NOT c.ativo
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM colaborador AS c
                    WHERE c.utilizador_id = u.id AND c.ativo
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM cliente AS c
                    WHERE c.utilizador_id = u.id
                )
            )
        )
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN false;
    END IF;

    DELETE FROM registo_utilizador
    WHERE utilizador_id = p_utilizador_id;

    UPDATE tentativa_login
    SET utilizador_id = NULL
    WHERE utilizador_id = p_utilizador_id;

    UPDATE auditoria
    SET utilizador_id = NULL
    WHERE utilizador_id = p_utilizador_id;

    UPDATE convite
    SET utilizador_criado_id = NULL
    WHERE utilizador_criado_id = p_utilizador_id;

    DELETE FROM permissao_colaborador
    WHERE colaborador_id = p_utilizador_id;

    DELETE FROM cliente
    WHERE utilizador_id = p_utilizador_id;

    DELETE FROM colaborador
    WHERE utilizador_id = p_utilizador_id;

    DELETE FROM utilizador
    WHERE id = p_utilizador_id;

    RETURN true;
END;
$$;

CREATE OR REPLACE FUNCTION core_marcar_notificacao_lida(
    p_notificacao_id bigint,
    p_utilizador_id bigint
)
RETURNS boolean
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE notificacao
    SET lida_em = COALESCE(lida_em, CURRENT_TIMESTAMP)
    WHERE id = p_notificacao_id
        AND utilizador_id = p_utilizador_id;

    RETURN FOUND;
END;
$$;

CREATE OR REPLACE FUNCTION core_criar_nota_interna(
    p_trabalho_id bigint,
    p_autor_id bigint,
    p_conteudo text
)
RETURNS bigint
LANGUAGE plpgsql
AS $$
DECLARE
    v_nota_id bigint;
    v_now timestamptz := CURRENT_TIMESTAMP;
BEGIN
    INSERT INTO nota (
        trabalho_id,
        autor_id,
        conteudo,
        visivel_cliente,
        criada_em,
        atualizada_em
    )
    VALUES (
        p_trabalho_id,
        p_autor_id,
        p_conteudo,
        false,
        v_now,
        v_now
    )
    RETURNING id INTO v_nota_id;

    RETURN v_nota_id;
END;
$$;

ALTER TABLE colaborador
    ADD COLUMN IF NOT EXISTS telefone varchar(50);

ALTER TABLE colaborador
    ADD COLUMN IF NOT EXISTS funcao_especialidade varchar(150);

CREATE OR REPLACE FUNCTION core_conceder_permissao_colaborador(
    p_colaborador_id bigint,
    p_codigo text,
    p_concedida_por_id bigint
)
RETURNS bigint
LANGUAGE plpgsql
AS $$
DECLARE
    v_permissao_id bigint;
BEGIN
    INSERT INTO permissao_colaborador (
        colaborador_id,
        codigo,
        concedida_por_id,
        criada_em
    )
    VALUES (
        p_colaborador_id,
        p_codigo,
        p_concedida_por_id,
        CURRENT_TIMESTAMP
    )
    ON CONFLICT (colaborador_id, codigo) DO NOTHING
    RETURNING id INTO v_permissao_id;

    IF v_permissao_id IS NULL THEN
        SELECT id
        INTO v_permissao_id
        FROM permissao_colaborador
        WHERE colaborador_id = p_colaborador_id AND codigo = p_codigo;
    END IF;

    RETURN v_permissao_id;
END;
$$;

CREATE OR REPLACE FUNCTION core_revogar_permissao_colaborador(
    p_colaborador_id bigint,
    p_codigo text
)
RETURNS boolean
LANGUAGE plpgsql
AS $$
BEGIN
    DELETE FROM permissao_colaborador
    WHERE colaborador_id = p_colaborador_id
        AND codigo = p_codigo;

    RETURN FOUND;
END;
$$;
