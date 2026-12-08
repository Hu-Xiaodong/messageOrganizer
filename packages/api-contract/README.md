# api-contract

这个目录存放前后端共享的接口契约。

M0 还没有真实业务接口，先占位。M1 起：

1. 启动 FastAPI 后，访问 <http://localhost:8000/openapi.json> 导出接口描述。
2. 用 `openapi-typescript` 生成 TypeScript 类型给 React 后台。
3. 后端改字段时，前端编译期就能发现不匹配。

计划文件：

```text
packages/api-contract/
├── openapi.json           # 从 FastAPI 导出的接口描述
└── generated/
    └── schema.d.ts        # 生成的 TypeScript 类型
```
