FROM node:22-alpine

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY hardhat.config.js ./
COPY contracts ./contracts
COPY scripts ./scripts
RUN npx hardhat compile

EXPOSE 8545
CMD ["sh", "-c", "RPC_PORT=${PORT:-8545}; npx hardhat node --hostname 0.0.0.0 --port $RPC_PORT & NODE_PID=$!; sleep 4; npx hardhat run scripts/deploy.js --network localhost; wait $NODE_PID"]
