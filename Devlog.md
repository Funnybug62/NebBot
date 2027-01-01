# Change Logs for when too lazy to write explanation page

# Part 1: Chess Interface and Nuanced Planning

The Engine requires an accurate representation of the board as well as a way for the user to communicate with the Engine. I initially planned to do this using a fully CPP system however I ran into problems with the board display so I switched to using JavaFX for the chess board display and processing user inputs. The inputs would then be sent to a “bridge” file that takes the user’s Java input and sends it to the CPP file that reads command lines. The reason I chose CPP is due to its speed (as a result of it being compiled directly into machine code) and while that speed difference is usually negligible in other systems, chess programming is a test of algorithmic efficiency and speed.

Making chess itself was a pretty simple process involving coding in special rules such as castling, double pawn pushes, and en passant. The only real variation from what was expected was the board representation. Intuitively, people would expect the board to be represented as a 2D matrix, however, that kind of representation would be incredibly inefficient i.e. finding pieces would require O(N^2) time. So while a 2D array would be intuitively natural, there are faster ways to represent the board.

Some alternate ways that computer scientists represent the board, are through 1D arrays, Bitboards. For the first version of the chess engine, I will be using a 1D array and eventually will transition to using Bitboards and binary operations (XOR operations) to implement Zobrist Hashing. A 1D array representation would be a 64 element integer array where each index represents a square of the chess board and the element at that index would be the piece on that square. 

# Part 2: Engine Setup and System Architecture

After some testing and minor bug fixes, the full chess engine is working and the Java files can communicate CPP files, albeit the files lack function at this point of development. 

 The primary files in this project are:

- CreateBoard.java
- EngineBridge.java
- Main.cpp
- eval.cpp
- search.cpp
- moveGen.cpp
- board.cpp

CreateBoard.java creates the board and sends user inputs to EngineBridge.java as well as receiving and making the engine’s moves. EngineBridge.java takes in user input from the java end and transforms it into a message that Main.cpp can receive and calculate the move for. The way that they communicate positions is through FEN strings. FEN strings are just strings that represent the chess position for each turn. Main.cpp will send over board information to other files in the cpp section of the project where they will work together to evaluate the position and search for the best move. Then once the engine has decided upon a best move it returns that to Main.cpp where it turns it into an algebraic move. This algebraic move is then deciphered by CreateBoard.java and displayed to the user.

For a primitive prototype of the engine, the evaluation function will be purely material-based and the search function will traverse the game state tree with no optimizations (pure negamax algorithm).

→ ~150ms on depth 4 (~10 Million NPS)

During this part of development I also encountered several gameplay bugs such as castling in check, incorrect castling code that led to players being able to summon rooks, castling even when they had moved rooks or kings, incorrect en passant logic. 

# Part 3: Basic Optimizations

The first basic optimizations I added were an Alpha-Beta Pruning method as well as a minimalist Piece Square Table Only (PeSTO) to give the engine a way to better evaluate positions. 

To understand these optimizations we first have to look at the Negamax search function. The Negamax gets every legal move for the current position in the form of a vector from moveGen.cpp. It then iterates through these recursively following the moves to a desired depth (4 at this point of development), exploring the complete state tree to that depth. Negamax primarily functions using the mathematical property that Max(a, b) = -min(-a, -b) where at each layer it will return -negamax(depth-1) where the function is defined as negamax(depth). By returning the negative of the next depth, it returns each positional evaluation from their respective perspectives without the need for separate logic paths for white and black.

Alpha-Beta Pruning is an algorithm that “prunes” the engine’s search tree. The alpha value serves as the best value that the maximizing player can get and the beta value the best value that the minimizing player could get. During a search, if the maximizing player searches a branch of the state tree down to a leaf node, it will find a “best path” that will be the alpha value. Now at the top of another branch, if it sees that the value is worse than its alpha value, there is no point in searching that branch and thus it can be “pruned”.

An example to better understand Alpha-Beta pruning is if you visited a store A looking for the cheapest item and you found it at $10, then you look into store B and see a price tag for $15. Because the opponent (Store B) will try to get you to spend as MUCH money as possible, that means the least they can do is $15 and thus you can just leave (”Prune”) store B. 

Secondly, I also implemented a PeStO table. A PeSTO table gives each piece points depending on what square it is on. I took the PeSTO table from an open-source forum (Chess Programming Wiki). I also made a minor mistake here by not doing a XOR operation on the square leading black pieces to think the good squares were on the white side. The way to solve this is to do a XOR operation on the square and 56. We use ^ 56 instead of 63 - square index because 63 - square index would flip not only the row, but also the column. by using a xor operation on the binary of the square index, it only flips the row and not the column. 

# Part 4: Secondary Basic Optimizations

Problems I noticed here: 

- Compiler problem
- Forgot some draw states → engine draws winning positions sometimes

First, I noticed a critical compiler error in my chess engine compile statement:

/usr/bin/clang++ -std=gnu++14 -g main.cpp board.cpp moveGen.cpp eval.cpp search.cpp -o chess_engine

where the -g in this compile statement causes the engine to prioritize transparency for debugging purposes. In a chess engine however where speed is everything a line like:

/usr/bin/clang++ -std=c++17 -O3 main.cpp board.cpp moveGen.cpp eval.cpp search.cpp -o chess_engine

The -O3 here tells it to focus solely on speed. This simple change boosted perft tests from 

1.1 Mnps to ~16.5 Mnps. 

There were also numerous smaller logical errors littered around the code that I cleaned up in this phase. Furthermore, at this current state of development I will implement several optimizations.

1. Quiescence Search 
2. MVV-LVA move ordering for Quiescence Search pruning
3. Iterative Deepening

Quiescence search is a simple evaluation heuristic that tells it to keep searching in “unstable” positions where pieces are hanging and such. MVV-LVA move ordering is a sorting method to order moves from most valuable victim for least valuable attacker in order to properly trade pieces and prune the search space for the best ordering of trades. 

Iterative deepening is more of a speed change. Instead of giving the engine an allotted depth to think to, you give it an allotted time to think to. This helps it manage time (i.e. 5 seconds per move) as well as being able to search much deeper in simpler positions than it would otherwise.

# Part 5: Bitboards

Most importantly, the bot needs a name now. I think it shall be henceforth known as the NebBot.

Bitboards are a critical step towards improving the NPS speed of the chess engine. Bitboards change the representation of the board from a slow mailbox 1D array system to a incredibly fast 64 bit integer representation.

So first, since the 64 bit integers are in binary, you have to have 12 integers, 1 for each piece for each color. This kind of separation is called “one hot encoding” to change categorical data to binary data. To perform operations and calculations on these 64 bit integers, you have to use bitwise operations. The primary optimization here is move generation. For example, if you wanted to generate all the moves for a knight, before you would have to loop through all the knight offsets and then check if every one of those squares was occupied and who was on the square. Now, with pre-generated knight masks the engine is able to get every knight move in one single array look up. 

Now, I’m getting ahead of myself but that just goes to show just how much more efficient bitboards are than a mailbox system. So how exactly does this work?

First of all, the basis of all the calculations are bitwise operations. They mainly consist of shifts (left and right signified by << and >>), AND operations (&), OR operations (|), XOR operations (^), and NOT operations (~). 

Additionally, beyond the 12 bitboards for each of the pieces, you should have a white occupancy bitboard, black occupancy bitboard, and an all occupancy bitboard to check move pseudo-legality. 

The easiest functions to implement are the jumper pieces (King and Knight) and the pawns. 

The way that I calculated the knights moves was that I would store a bitboard in a size 64 array. This array would represent the board but I would precompute every move from every square before starting the engine. This way, when the engine wants to search a path, all it has to do is look up an index in the precomputed knightMasks array and pull the bitboard. The way you precompute the knight masks is by going through each square and building the mask by using left shifts based on the knight move offsets (and checking the bounds of course). 

The king works similarly however it requires an “isSquareAttacked” function that checks whether or not a king is able to safely move to a square. The process of building a mask goes as such:

1. Initialize an empty unsigned 64 bit integer
2. Use |= operations to add bits to the mask
3. What bits? you can use a << to move a 1ULL into the correct position in the entire bitboard.
    1. A key error I made here was not using a 1ULL and only using 1. Using 1ULL makes it have leading 0s that are not there when using 1
4. The whole operation should look something like: mask |= (1ULL << (NEW_ROW * 8 + NEW_FILE))

The pawns were another key point of optimization. Before bitboards, you had to loop through every pawn and check for both the single and double push. Now, because you have a bitboard with every white pawn and a bitboard with every black pawn, you can push every single pawn at once and check collisions with an & ~ operation. this basically ensures that the pawns that are pushed can only go to squares with no pieces on them (that you can grab from your all occupancy bitboard). 

The absolute hardest part of this entire project, the slider piece bitboards. So initially I grab a bitboard that contains the positions of all of the pieces blocking the piece currently having moves generated. this gives “x-ray” moves as well though so we want some way to get rid of the blocked paths. The first step is to multiply the blocker bitboard by a “magic number” from a predetermined table that moves all blocker bits to the first N bits of the bitboard. The magic numbers are determined as such so that no two blocker conformations have the same result, producing a completely unique and hashable index (after right shifting by 64-bitcount to get a normal number). We then plug this into a table that is built once at the beginning of the program so that finding moves is literally just solving an equation and an array look up. The table is built using slow looping but only runs once at the beginning of the program. 

# Part 6: Continued Search Optimization

Before I continue onto building a NNUE, I want to add in some more search optimizations (albeit rather simple ones). 

1. Null move pruning (NMP)
2. Late Move Reductions
3. Transposition Table
4. Move-ordering optimizations for quiet moves (basically opposite of Q-search)

Null move pruning is a simple search optimization that asks: “what would happen if I did nothing this turn and just let my opponent move twice.” If that results in a position where I am still winning, then my opponent would never let me reach that position and thus we can prune it. An important distinction to make is that you can’t do back to back null pruning. 

Late move reductions are another search optimization. This makes it so that every move past the first few are searched to reduced depths given a set of circumstances (more generally designated as “quiet” moves). If the reduced search finds a good move, it is then re-searched at max depth. This follows the philosophy that as the search goes on, the engine will be increasingly likely to find a best move.

Finally, I also forgot to actually implement Transposition Tables after making a Zobrist Hashing system. The Table contains information about the eval and best move for every position, allowing the engine to skip evaluation as well as ordering that TT move at the beginning to check if it is a good move. This further speeds up pruning.

# Part 7: NNUE

#### Initial Planning:

NNUEs work by incrementally updating evaluations rather than a full multiplication every compute. The architecture will be 768 input neurons (12 pieces, 64 squares per piece = 768 input neurons) into a 256 neuron hidden layer (powers of two easier for computers to deal with). A critical part of this is that it is running this in parallel with another evaluation for the opposite side (obtained via XOR 56 on my bitboard) this is an important trick that gives you two “halves” each representing the board from a different player’s perspective. The benefit is that it reduces positional advantages to absolute ideas rather than specific squares. The merging will be by appending each of the 256 element vectors onto each other giving us a 512 element vector. This will then be converted to a 32 element vector to go through ReLU, passed through the weights and biases again (still 32 elements though) and through ReLU again. Finally it will be converted into one output score as the evaluation.

In order to train my bot, it needs to not only be trained on real positions, but also on the ones it might encounter in its eval. This led me to the conclusion that generating data off of the positions found in the search function during self-play is the best way to get data. It will then predict an evaluation, compare it to stockfish using a loss function, update it’s weights and biases and so on. More specifically I plan on using MSE for the loss function so as to heavily enforce errors. That being said MSE also has the drawback of being sensitive to noisy/errored data; however, we can assume stockfish is always right as it is already far better than humans. 

So building it the first step is data processing. pretty simple just grab positions from the csv, strip down to fen and score, and then fillna the mate columns with +-3000. Finally to normalize the data squash all the scores down with tanh (so it doesn’t overfit on mate positions because of the MSE). Then encode the fens to 2 vectors of size 768 one from white perspective one from black perspective with switched pieces and flipped board. the output score should also be thrown through tanh to produce a value between -1 and 1. 

I made some changes to the architecture as the result of thinking it wasn’t deep enough because of two bugs (discussed later). I realize now the architecture isn’t the problem and I’ve made it far too deep for this task. The power of the NNUE actually comes from its shallow structure that allows for quick evaluations. especially on the 512→32→32 layers with few operations. so the architecture for the time being is going to be a shared layer of 768 features into 2 256 parts which are then appended back to back and then it goes 512→512→256→128→64→1. this is way too deep so after im done messing around with the accumulator I will revert it back to the 768→256→512→32→32→1 setup. The two bugs that I discovered was that the eval function is expected to return an evaluation from the white perspective whereas the model was trained to return a STM evaluation. The other bug was slightly more subtle but I was missing a ^56 in the board creation resulting in the evaluation function producing an incorrect input to feed the NNUE.

one cool little tidbit I found out about was cache friendly storage. storing the data in a way so that sequential access can take advantage of the CPU grabbing multiple bytes of data in one go. currently my data is stored in a 256x768 so its each feature and then its neurons. when im building the accumulator im going to grab it by each neuron which means im getting a new cache line every single time. so im gonna transpose it so that its 768x256.

I also moved most of the NNUE stuff into a separate file set called nnue.{h, cpp}. the code all remained the same but this was for readability and also to get rid of a circular dependency problem between the board and eval files. 

# Part 8: Fixing Everything (and more search optimizations)

Some problems right now: search only goes up to depth 2 on complex positions because of Q search explosion. And also the eval is still a bit wonky but at least the full architecture is fine now

To fix the Q search explosion is basically where the Q search sees a lot of different captures and keeps extending but that wastes a ton of time. To solve this I had a Static Exchange Evaluator (SEE) which just outputs which player will come out on top if they keep capturing with their cheapest pieces. I had a minor bug where my SEE would come up one move short due to the structuring of my loop but that was fixed. 

I also made some changes to optimize the searching:

Move ordering. With alpha beta pruning, the earlier that good moves come up, the more that you cutoff/prune (because the tree constantly expands at each depth). I score moves and then use an insertion sort (ngl forget why i chose this. low move count per position though so it doesn’t really matter). Here is how I scored my moves

| Order | Move Type | Score |
| --- | --- | --- |
| 1 | TT Move | 20,000,000 |
| 2 | Captures (MVV-LVA) | 100,000 + 11 to 55 |
| 3 | Killer Move 1 | 90,000 |
| 4 | Killer Move 2 | 80,000 |
| 5 | Others | 0 to 70,000 |

The TT move is the best move from the last time you searched this position. The captures are ordered by MVV-LVA scoring from 11 to 55. Killer moves are just moves that caused a beta cutoff meaning that they were good enough to prune branches in that position. finally the history/other moves are scored by everytime they cause a cutoff they gain depth^2 score capped at 70,000 to keep them below the killers. 

Principle Variation Search (PVS). PVS runs off of the belief that your first move will likely be your best (off the idea of move ordering). like it is really really reliant on you having good move ordering heuristics. anyways what it does is it uses your best move as the alpha and beta and at every position instead of evaluating you just ask if it is better or worse than the first move. if its worse, you can prune the whole branch but if it is better then you have to re-evaluate it and extend the search. I also changed the LMR to run off a logarithmic scale where deeper moves were reduced more, specifically, 0.75 + ln(depth) * ln(moveCount) / 2.25. I also made the Null Move Pruning far more aggressive with 3 moves minimum and gaining depth/4 at every depth (so depth - 3 - depth/4).

Some more minor bugs that I fixed were:

- made the q search and tt table lookup happen before i generate moves.
- made the 50 move rule actually work
- made faster mates more preferred → solved end game stalling
- fixed the en passant capture visuals
- added insufficient material draws (useful cuz bot could accidentally trade into a king x minor piece end game).

I also had claude build me an arena where i can give commands to test my bot against stockfish at different elos and predict its own strength. as of right now it was at 21-2-17 (WDL) against stockfish 18 at 2200 elo.