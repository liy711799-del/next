ARG BUILDER_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/align-frontend-builder:v1.0.0-amd64
FROM ${BUILDER_IMAGE} AS builder

COPY package.json pnpm-lock.yaml package-lock.json* ./
RUN HUSKY=0 pnpm install --frozen-lockfile

COPY . .
# pnpm-workspace.yaml 仅含 allowBuilds，无 packages 字段；pnpm 9 在 build 阶段会报错
RUN rm -f pnpm-workspace.yaml && pnpm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 5173
CMD ["nginx", "-g", "daemon off;"]
