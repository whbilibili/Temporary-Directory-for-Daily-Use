// Generated from FastAPI OpenAPI. Run npm run api:generate to update.
export interface paths {
    "/api/v1/operator/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Current Operator */
        get: operations["current_operator_api_v1_operator_session_get"];
        put?: never;
        /** Exchange Session */
        post: operations["exchange_session_api_v1_operator_session_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/target/capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Capabilities */
        get: operations["capabilities_api_v1_target_capabilities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create */
        post: operations["create_api_v1_sessions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read */
        get: operations["read_api_v1_sessions__session_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sessions/{session_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Send Message */
        post: operations["send_message_api_v1_sessions__session_id__messages_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sessions/{session_id}/plans/{version}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Plan Projection */
        get: operations["plan_projection_api_v1_sessions__session_id__plans__version__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sessions/{session_id}/confirmations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Confirm Build */
        post: operations["confirm_build_api_v1_sessions__session_id__confirmations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Snapshot */
        get: operations["snapshot_api_v1_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}/resources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Resources */
        get: operations["resources_api_v1_runs__run_id__resources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Events */
        get: operations["events_api_v1_runs__run_id__events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume */
        post: operations["resume_api_v1_runs__run_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/healthz": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_api_v1_healthz_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AccessLink */
        AccessLink: {
            /** Label */
            label: string;
            /** Url */
            url: string;
        };
        /** Application */
        Application: {
            /** Name */
            name: string;
            /** Description */
            description: string;
        };
        /** ApplicationPlan */
        ApplicationPlan: {
            app: components["schemas"]["Application"];
            /** Tables */
            tables: components["schemas"]["TableSpec"][];
            /** Relations */
            relations?: components["schemas"]["RelationSpec"][];
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: 1;
            /** Plan Id */
            plan_id: string;
            /** Version */
            version: number;
            /**
             * Status
             * @default review
             * @enum {string}
             */
            status: "review" | "confirmed";
        };
        /** CapabilityReport */
        CapabilityReport: {
            /**
             * State
             * @enum {string}
             */
            state: "not_configured" | "unavailable" | "readable";
            /**
             * Can Read Target
             * @default unknown
             * @enum {string}
             */
            can_read_target: "supported" | "unsupported" | "unknown";
            /**
             * Can Read Table Structure
             * @default unknown
             * @enum {string}
             */
            can_read_table_structure: "supported" | "unsupported" | "unknown";
            /**
             * Can Create Base
             * @default unknown
             * @enum {string}
             */
            can_create_base: "supported" | "unsupported" | "unknown";
            /**
             * Can Create Tables
             * @default unknown
             * @enum {string}
             */
            can_create_tables: "supported" | "unsupported" | "unknown";
            /**
             * Can Create Fields
             * @default unknown
             * @enum {string}
             */
            can_create_fields: "supported" | "unsupported" | "unknown";
            /**
             * Can Create Relations
             * @default unknown
             * @enum {string}
             */
            can_create_relations: "supported" | "unsupported" | "unknown";
            /** Server Version */
            server_version?: string | null;
            /**
             * Sampled Table
             * @default false
             */
            sampled_table: boolean;
            /**
             * Sampled Fields
             * @default 0
             */
            sampled_fields: number;
            /** Reason */
            reason?: string | null;
        };
        /** ConfirmRequest */
        ConfirmRequest: {
            /** Version */
            version: number;
            /** Plan Hash */
            plan_hash: string;
            /** Target Key */
            target_key: string;
        };
        /** ConfirmResponse */
        ConfirmResponse: {
            /** Run Id */
            run_id: string;
            /** State */
            state: string;
            /** Locked Version */
            locked_version: number;
        };
        /** ConfirmedTargetSummary */
        ConfirmedTargetSummary: {
            /** Instance */
            instance: string;
            /** Label */
            label: string | null;
            /** Scope Hint */
            scope_hint: string | null;
        };
        /** DecimalConfig */
        DecimalConfig: {
            /**
             * Required
             * @default false
             */
            required: boolean;
            /**
             * Precision
             * @default 2
             */
            precision: number;
        };
        /** DecimalField */
        DecimalField: {
            /** Ref */
            ref: string;
            /** Name */
            name: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "decimal";
            config?: components["schemas"]["DecimalConfig"];
        };
        /** FailureReceipt */
        FailureReceipt: {
            /** Step Key */
            step_key: string;
            /** Status */
            status: number | null;
            /** Request Id */
            request_id: string | null;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Health */
        Health: {
            /**
             * Status
             * @enum {string}
             */
            status: "ok" | "unavailable";
            /**
             * Schema
             * @enum {string}
             */
            schema: "ready" | "stale";
            /** Operator Configured */
            operator_configured: boolean;
            /** Model Configured */
            model_configured: boolean;
            /** Nocodb Configured */
            nocodb_configured: boolean;
        };
        /** MessageReply */
        MessageReply: {
            reply: components["schemas"]["PublicMessage"];
            /**
             * Kind
             * @enum {string}
             */
            kind: "clarify" | "consult" | "plan_ready";
            /** Plan Version */
            plan_version: number | null;
        };
        /** MessageRequest */
        MessageRequest: {
            /**
             * Client Message Id
             * Format: uuid
             */
            client_message_id: string;
            /** Text */
            text: string;
            /** Base Version */
            base_version?: number | null;
        };
        /** OperatorSession */
        OperatorSession: {
            /** Operator Id */
            operator_id: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /** PlainConfig */
        PlainConfig: {
            /**
             * Required
             * @default false
             */
            required: boolean;
        };
        /** PlainField */
        PlainField: {
            /** Ref */
            ref: string;
            /** Name */
            name: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "date_time" | "long_text" | "number" | "person" | "phone" | "short_text";
            config?: components["schemas"]["PlainConfig"];
        };
        /** PlanProjection */
        PlanProjection: {
            plan: components["schemas"]["ApplicationPlan"];
            /** Plan Hash */
            plan_hash: string;
            /** Diff */
            diff?: {
                [key: string]: unknown;
            } | null;
            target: components["schemas"]["TargetSummary"];
        };
        /** PlanVersionSummary */
        PlanVersionSummary: {
            /** Version */
            version: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** PublicMessage */
        PublicMessage: {
            /** Id */
            id: string;
            /** Role */
            role: string;
            /** Status */
            status: string;
            /** Content */
            content: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** RelationSpec */
        RelationSpec: {
            /** Ref */
            ref: string;
            /** Name */
            name: string;
            /** Source Table Ref */
            source_table_ref: string;
            /** Target Table Ref */
            target_table_ref: string;
            /**
             * Cardinality
             * @constant
             */
            cardinality: "many_to_one";
        };
        /** ResourceCounts */
        ResourceCounts: {
            /** Base */
            base: number;
            /** Table */
            table: number;
            /** Field */
            field: number;
            /** Relation */
            relation: number;
        };
        /** ResumeRequest */
        ResumeRequest: {
            /**
             * Request Id
             * Format: uuid
             */
            request_id: string;
        };
        /** ResumeResponse */
        ResumeResponse: {
            /** Run Id */
            run_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "QUEUED" | "RUNNING" | "VERIFYING" | "PAUSED";
            /**
             * Resume Result
             * @enum {string}
             */
            resume_result: "accepted" | "already_requested" | "reconciliation_required";
        };
        /** RunSnapshot */
        RunSnapshot: {
            /** Run Id */
            run_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "QUEUED" | "RUNNING" | "VERIFYING" | "PAUSED" | "COMPLETED" | "FAILED";
            /** Locked Version */
            locked_version: number;
            /**
             * Mode
             * @enum {string}
             */
            mode: "create_base" | "existing_base";
            target: components["schemas"]["ConfirmedTargetSummary"];
            /** Last Seq */
            last_seq: number;
            /** Reason */
            reason: string | null;
            failure_receipt: components["schemas"]["FailureReceipt"] | null;
            /** Reconciliation Required */
            reconciliation_required: boolean;
            /** Steps */
            steps: components["schemas"]["StepSummary"][];
            verified_counts: components["schemas"]["ResourceCounts"];
            /** Access Links */
            access_links: components["schemas"]["AccessLink"][];
        };
        /** SelectConfig */
        SelectConfig: {
            /**
             * Required
             * @default false
             */
            required: boolean;
            /** Options */
            options: string[];
        };
        /** SelectField */
        SelectField: {
            /** Ref */
            ref: string;
            /** Name */
            name: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "single_select";
            config: components["schemas"]["SelectConfig"];
        };
        /** SessionDetail */
        SessionDetail: {
            /** Session Id */
            session_id: string;
            /** Messages */
            messages: components["schemas"]["PublicMessage"][];
            /** Plan Versions */
            plan_versions: components["schemas"]["PlanVersionSummary"][];
            /** Active Plan Version */
            active_plan_version: number | null;
            /** Run Id */
            run_id: string | null;
        };
        /** SessionExchange */
        SessionExchange: {
            /**
             * Access Code
             * Format: password
             */
            access_code: string;
        };
        /** SessionReference */
        SessionReference: {
            /** Session Id */
            session_id: string;
        };
        /** StepSummary */
        StepSummary: {
            /** Step Key */
            step_key: string;
            /** Phase */
            phase: string;
            /** Resource Ref */
            resource_ref: string;
            /** Resource Label */
            resource_label: string;
            /**
             * Status
             * @enum {string}
             */
            status: "PENDING" | "RUNNING" | "VERIFIED" | "FAILED" | "UNKNOWN";
            /** Reason */
            reason: string | null;
        };
        /** TableSpec */
        TableSpec: {
            /** Ref */
            ref: string;
            /** Name */
            name: string;
            /** Description */
            description: string;
            /** Display Field Ref */
            display_field_ref?: string | null;
            /** Fields */
            fields: (components["schemas"]["PlainField"] | components["schemas"]["SelectField"] | components["schemas"]["DecimalField"])[];
        };
        /** TargetPreview */
        TargetPreview: {
            target: components["schemas"]["TargetSummary"];
            /**
             * Api Variant
             * @default unknown
             * @enum {string}
             */
            api_variant: "v3" | "v2" | "unknown";
            capabilities: components["schemas"]["CapabilityReport"];
            /** Target Key */
            target_key?: string | null;
            /** Instance */
            instance?: string | null;
            /** Scope Hint */
            scope_hint?: string | null;
            /**
             * Writes Enabled
             * @default false
             */
            writes_enabled: boolean;
        };
        /** TargetSummary */
        TargetSummary: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "disabled" | "create_base" | "existing_base";
            /** Label */
            label?: string | null;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** VerifiedResource */
        VerifiedResource: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "base" | "table" | "field" | "relation";
            /** Logical Ref */
            logical_ref: string;
            /** Platform Id */
            platform_id: string;
            /** Label */
            label: string;
            /** Derived */
            derived: boolean;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    current_operator_api_v1_operator_session_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OperatorSession"];
                };
            };
        };
    };
    exchange_session_api_v1_operator_session_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SessionExchange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OperatorSession"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    capabilities_api_v1_target_capabilities_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TargetPreview"];
                };
            };
        };
    };
    create_api_v1_sessions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionReference"];
                };
            };
        };
    };
    read_api_v1_sessions__session_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_message_api_v1_sessions__session_id__messages_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MessageRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageReply"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_projection_api_v1_sessions__session_id__plans__version__get: {
        parameters: {
            query?: {
                view?: "json" | "markdown";
            };
            header?: never;
            path: {
                session_id: string;
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PlanProjection"];
                    "text/markdown": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    confirm_build_api_v1_sessions__session_id__confirmations_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConfirmRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConfirmResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    snapshot_api_v1_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunSnapshot"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resources_api_v1_runs__run_id__resources_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VerifiedResource"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    events_api_v1_runs__run_id__events_get: {
        parameters: {
            query?: {
                after_seq?: number;
            };
            header?: {
                "last-event-id"?: number | null;
            };
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_api_v1_runs__run_id__resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResumeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ResumeResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    health_api_v1_healthz_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
        };
    };
}
