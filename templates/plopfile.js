const fs = require('fs');
const path = require('path');
const { execSync, spawnSync } = require('child_process');

module.exports = function (plop) {
    const API_REPO_URL = 'git@github.com:dreamsquad-team/boilerplate-ai-api.git';
    const API_REPO_BRANCH = 'main';

    // =========================================================================
    // HELPERS & PARTIALS
    // =========================================================================
    plop.setHelper('eq', function (a, b) {
        return a === b;
    });

    const headerPartial = fs.readFileSync(path.resolve(__dirname, 'plop/apps/lambdas/partials/project_header.toml.hbs'), 'utf8');
    plop.setPartial('project_header', headerPartial);

    const toolingPartial = fs.readFileSync(path.resolve(__dirname, 'plop/apps/lambdas/partials/tooling.toml.hbs'), 'utf8');
    plop.setPartial('tooling_toml', toolingPartial);

    const terragruntIncludePartial = fs.readFileSync(path.resolve(__dirname, 'plop/infra/partials/terragrunt_include.hcl.hbs'), 'utf8');
    plop.setPartial('terragrunt_include', terragruntIncludePartial);

    const projectNameVariablePartial = fs.readFileSync(path.resolve(__dirname, 'plop/infra/partials/project_name_variable.tf.hbs'), 'utf8');
    plop.setPartial('project_name_variable', projectNameVariablePartial);

    // =========================================================================
    // ACTIONS CUSTOMIZADAS
    // =========================================================================
    plop.setActionType('poetryInstall', function (answers, config, plopObj) {
        const destPath = path.resolve(__dirname, plopObj.renderString(config.path, answers));
        console.log(`\nInstalando dependências via Poetry em: ${destPath}...`);
        try {
            execSync('poetry install', { stdio: 'inherit', cwd: destPath });
            return 'Dependências instaladas com sucesso!';
        } catch (err) {
            throw new Error('[ERRO] Falha ao rodar poetry install. Verifique se o diretório está correto.');
        }
    });

    plop.setActionType('friendlyNotice', function (answers, config, plopObj) {
        const message = plopObj.renderString(config.message || '', answers);
        console.log(`\n${message}\n`);
        return 'Aviso exibido';
    });

    plop.setActionType('cloneApiTemplate', function () {
        const destPath = path.resolve(__dirname, '../apps/api');

        if (fs.existsSync(destPath)) {
            return 'apps/api já existe, pulando clone do template da API.';
        }

        const cloneArgs = ['clone', '--depth', '1'];
        if (API_REPO_BRANCH) {
            cloneArgs.push('--branch', API_REPO_BRANCH);
        }
        cloneArgs.push(API_REPO_URL, destPath);

        console.log(`\nClonando template da API em: ${destPath}...`);
        const cloneResult = spawnSync('git', cloneArgs, { stdio: 'inherit' });

        if (cloneResult.status !== 0) {
            throw new Error(
                '[ERRO] Falha ao clonar o repositório da API. Verifique acesso SSH ao GitHub e tente novamente.'
            );
        }

        fs.rmSync(path.join(destPath, '.git'), { recursive: true, force: true });
        fs.rmSync(path.join(destPath, '.gitmodules'), { force: true });

        return 'Template da API clonado e desvinculado do Git original com sucesso.';
    });

    function buildInfraReminder(modules) {
        const selected = new Set(modules || []);
        const reminderLines = [];

        if (selected.has('s3')) {
            reminderLines.push('- Configurar buckets no terragrunt.hcl do modulo s3');
        }
        if (selected.has('ecs')) {
            reminderLines.push('- Ajustar vpc_id e subnet_ids no modulo ecs');
        }
        if (selected.has('ssm')) {
            reminderLines.push('- Definir variaveis/parametros de ambiente no modulo ssm');
        }

        if (reminderLines.length === 0) {
            return '';
        }

        const width = 88;
        const border = '+' + '-'.repeat(width - 2) + '+';
        const row = function (text) {
            return ('| ' + text).padEnd(width - 1, ' ') + '|';
        };

        return [
            border,
            row('LEMBRETE: revise essas configuracoes antes do apply'),
            border,
            row('Lembretes pos-geracao de infra:'),
            ...reminderLines.map(row),
            border
        ].join('\n');
    }

    function ensureGlobalInfraBootstrap() {
        var rootPath = path.resolve(__dirname, '../infra/modules/root.hcl');
        var iamOidcPath = path.resolve(__dirname, '../infra/modules/iam-oidc');

        if (!fs.existsSync(rootPath) || !fs.existsSync(iamOidcPath)) {
            throw new Error('[ERRO] Infra base não configurada. Rode "npm run config" antes de usar o plop.');
        }
    }

    // =========================================================================
    // GERADOR 1: APP + INFRA
    // =========================================================================
    plop.setGenerator('lambda', {
        description: 'Gera estrutura de Lambda em Python e módulos de infraestrutura',
        prompts: [
            { type: 'input', name: 'name', message: 'Qual o nome da lambda/app? (ex: ocr-service)' },
            {
                type: 'list',
                name: 'trigger',
                message: 'Qual será o template base?',
                choices: [
                    { name: 'Default (API Gateway - Mínima)', value: 'default' },
                    { name: 'Textract (Processamento de Arquivos)', value: 'textract' }
                ]
            }
        ],
        actions: function (data) {
            ensureGlobalInfraBootstrap();

            var destPath = '../apps/lambdas/{{name}}/';
            var templatePath = 'plop/apps/lambdas/lambda-{{trigger}}/';
            var actions = [];

            actions.push(
                { type: 'add', path: destPath + 'pyproject.toml', templateFile: templatePath + 'pyproject.toml.hbs' },
                { type: 'add', path: destPath + 'main.py', templateFile: templatePath + 'main.py.hbs' },
                { type: 'add', path: destPath + 'config/settings.py', templateFile: templatePath + 'settings.py.hbs' },
                { type: 'add', path: destPath + '.lambdaignore', templateFile: 'plop/apps/lambdas/common/.lambdaignore.hbs' },
                { type: 'add', path: destPath + '.python-version', templateFile: 'plop/apps/lambdas/common/.python-version.hbs' },
                { type: 'add', path: destPath + 'config/__init__.py', template: '' },
                {
                    type: 'add',
                    path: destPath + '.env',
                    templateFile: 'plop/apps/lambdas/lambda-default/.env.hbs',
                    skip: function (answers) {
                        return answers.trigger !== 'default' ? 'Sem necessidade de .env para este template.' : false;
                    }
                },
                { type: 'poetryInstall', path: destPath }
            );

            var infraBase = '../infra/modules/';
            var existingModules = [];
            var infraModules = [];

            if (data.trigger === 'default') {
                infraModules = ['lambda', 'apigw', 'ssm'];
            } else {
                infraModules = ['lambda', 's3'];
            }

            infraModules.forEach(mod => {
                var moduleDir = path.resolve(__dirname, `../infra/modules/${mod}`);
                if (!fs.existsSync(moduleDir)) {
                    actions.push({
                        type: 'addMany',
                        destination: infraBase + mod + '/',
                        base: `plop/infra/modules/${mod}/`,
                        templateFiles: `plop/infra/modules/${mod}/**/*.hbs`
                    });
                } else {
                    existingModules.push(mod);
                }
            });

            if (existingModules.length > 0) {
                data.existing_modules = existingModules.join(', ');
                actions.push({
                    type: 'friendlyNotice',
                    message: 'Infra já existente, pulando criação de: {{existing_modules}}'
                });
            }

            var lambdaReminder = buildInfraReminder(infraModules);
            if (lambdaReminder) {
                actions.push({
                    type: 'friendlyNotice',
                    message: lambdaReminder
                });
            }

            return actions;
        }
    });
    // =========================================================================
    // GERADOR 1.1: API (APP + INFRA)
    // =========================================================================
    plop.setGenerator('api', {
        description: 'Clona app base da API e gera módulos de infraestrutura (bedrock-guardrails, ecr, ecs, s3 e ssm)',
        prompts: [],
        actions: function (data) {
            ensureGlobalInfraBootstrap();

            var infraBase = '../infra/modules/';
            var existingModules = [];
            var actions = [
                { type: 'cloneApiTemplate' },
                { type: 'poetryInstall', path: '../apps/api/' }
            ];

            ['bedrock-guardrails', 'ecr', 'ecs', 's3', 'ssm'].forEach(mod => {
                var moduleDir = path.resolve(__dirname, `../infra/modules/${mod}`);
                if (!fs.existsSync(moduleDir)) {
                    actions.push({
                        type: 'addMany',
                        destination: infraBase + mod + '/',
                        base: `plop/infra/modules/${mod}/`,
                        templateFiles: `plop/infra/modules/${mod}/**/*.hbs`
                    });
                } else {
                    existingModules.push(mod);
                }
            });

            if (existingModules.length > 0) {
                data.existing_modules = existingModules.join(', ');
                actions.push({
                    type: 'friendlyNotice',
                    message: 'Infra já existente, pulando criação de: {{existing_modules}}'
                });
            }

            var apiReminder = buildInfraReminder(['bedrock-guardrails', 'ecr', 'ecs', 's3', 'ssm']);
            if (apiReminder) {
                actions.push({
                    type: 'friendlyNotice',
                    message: apiReminder
                });
            }

            return actions;
        }
    });


    // =========================================================================
    // GERADOR 2: INFRAESTRUTURA (TERRAFORM / TERRAGRUNT)
    // =========================================================================
    plop.setGenerator('infra-stack', {
        description: 'Gera módulos de infraestrutura selecionáveis (ou todos de uma vez)',
        prompts: [
            {
                type: 'list',
                name: 'module_selection_mode',
                message: 'Como deseja selecionar os módulos de infra?',
                choices: [
                    { name: 'Todos os módulos', value: 'all' },
                    { name: 'Preset Lambda (lambda, apigw, s3, ssm)', value: 'lambda_stack' },
                    { name: 'Preset API (ecr, ecs, s3, ssm, bedrock-guardrails)', value: 'api_stack' },
                    { name: 'Seleção manual por módulo', value: 'custom' }
                ]
            },
            {
                type: 'checkbox',
                name: 'modules_custom',
                message: 'Selecione os módulos manualmente:',
                pageSize: 12,
                loop: false,
                choices: [
                    { name: 'Lambda', value: 'lambda' },
                    { name: 'API Gateway', value: 'apigw' },
                    { name: 'S3', value: 's3' },
                    { name: 'SSM', value: 'ssm' },
                    { name: 'ECR', value: 'ecr' },
                    { name: 'ECS', value: 'ecs' },
                    { name: 'Bedrock Guardrails', value: 'bedrock-guardrails' }
                ],
                when: function (answers) {
                    return answers.module_selection_mode === 'custom';
                },
                validate: function (answers) {
                    if (!answers || answers.length === 0) {
                        return 'Selecione pelo menos um módulo.';
                    }
                    return true;
                }
            },

        ],
        actions: function (data) {
            ensureGlobalInfraBootstrap();

            var destBase = '../infra/modules/';
            var actions = [];
            var existingModules = [];
            var allModules = ['lambda', 'apigw', 's3', 'ssm', 'ecr', 'ecs', 'bedrock-guardrails'];
            var lambdaStackModules = ['lambda', 'apigw', 's3', 'ssm'];
            var apiStackModules = ['ecr', 'ecs', 's3', 'ssm', 'bedrock-guardrails'];
            var modulesToGenerate = [];

            if (data.module_selection_mode === 'all') {
                modulesToGenerate = allModules;
            } else if (data.module_selection_mode === 'lambda_stack') {
                modulesToGenerate = lambdaStackModules;
            } else if (data.module_selection_mode === 'api_stack') {
                modulesToGenerate = apiStackModules;
            } else {
                modulesToGenerate = data.modules_custom || [];
            }

            modulesToGenerate.forEach(mod => {
                var moduleDir = path.resolve(__dirname, `../infra/modules/${mod}`);
                if (!fs.existsSync(moduleDir)) {
                    actions.push({
                        type: 'addMany',
                        destination: destBase + mod + '/',
                        base: `plop/infra/modules/${mod}/`,
                        templateFiles: `plop/infra/modules/${mod}/**/*.hbs`
                    });
                } else {
                    existingModules.push(mod);
                }
            });

            if (existingModules.length > 0) {
                data.existing_modules = existingModules.join(', ');
                actions.push({
                    type: 'friendlyNotice',
                    message: 'Infra já existente, pulando criação de: {{existing_modules}}'
                });
            }

            var infraStackReminder = buildInfraReminder(modulesToGenerate);
            if (infraStackReminder) {
                actions.push({
                    type: 'friendlyNotice',
                    message: infraStackReminder
                });
            }

            return actions;
        }
    });
};
