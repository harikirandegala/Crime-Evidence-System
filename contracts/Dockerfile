FROM node:22-alpine

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY hardhat.config.js ./
COPY contracts ./contracts
COPY scripts ./scripts
RUN npx hardhat compile

EXPOSE 8545
CMD ["sh", "-c", "npx hardhat node --hostname 0.0.0.0 --port 8545 & NODE_PID=$!; sleep 3; npx hardhat run scripts/deploy.js --network localhost; wait $NODE_PID"]
